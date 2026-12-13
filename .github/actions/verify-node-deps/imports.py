#!/usr/bin/env python3
"""Fail when source code imports a package that package.json does not declare.

Such an import only works because some other package happens to install it
(hoisting). It breaks when that package drops it, and it hides incomplete
package swaps: a bot PR that replaces package A with B in package.json leaves
every `import ... from 'A'` behind, and the app still builds.

Reads source text only (no node_modules needed). Local aliases are skipped:
relative paths, `@/`, `~/`, `#`, `$`, `x:` prefixes, tsconfig/jsconfig `paths`,
names that are top-level folders of the project, its src/ or its baseUrl, and
alias keys found in vite/webpack/babel/metro config files. Type declarations
(*.d.ts) and *.example.* files (inert templates) are not scanned; `pkg@1.2.3`
counts as `pkg`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".astro"}
PRUNE = {"node_modules", ".git", "dist", "build", "out", ".next", ".nuxt", ".expo", ".cache", ".strapi",
         ".tmp", "coverage", "android", "ios", "vendor", "public", "storybook-static", ".turbo",
         ".svelte-kit", ".output", ".vercel", ".wrangler"}
CONFIG_RE = re.compile(r"^(vite|vitest|webpack|babel|metro|next|nuxt|craco|rollup|astro|svelte)\.config\.|^\.babelrc")

BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
LINE_COMMENT = re.compile(r"(?m)^\s*//.*$")
SPECIFIERS = [
    re.compile(r"(?m)^\s*(?:import|export)\s(?:[^'\"`]*?\s)?from\s*['\"]([^'\"\n]+)['\"]"),
    re.compile(r"(?m)^\s*import\s*['\"]([^'\"\n]+)['\"]"),
    re.compile(r"\b(?:require|import)\s*\(\s*['\"]([^'\"\n]+)['\"]\s*\)"),
]
# alias keys in bundler/babel configs: '@components': './src/...', find: '@x', alias: { utils: path.resolve(...) }
ALIAS_KEYS = [
    re.compile(r"['\"]?([@~#$\w][\w@~#$./-]*?)/?\*?['\"]?\s*:\s*(?:['\"]\.{0,2}/|(?:path\.)?(?:resolve|join)\(|fileURLToPath\(|new URL\()"),
    re.compile(r"\bfind\s*:\s*['\"]([^'\"]+)['\"]"),
]


def node_builtins() -> set[str]:
    try:
        out = subprocess.run(["node", "-p", "require('module').builtinModules.join(' ')"],
                             capture_output=True, text=True, timeout=30, check=True).stdout
        return set(out.split())
    except (OSError, subprocess.SubprocessError):
        print("::error title=[VERIFY] Imports::node not found (needed for the list of Node built-in modules)")
        sys.exit(1)


def load_jsonc(path: Path) -> dict:
    """tsconfig-style JSON: comments and trailing commas allowed. {} when unreadable."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    out, i, n, in_str = [], 0, len(text), False
    while i < n:  # strip comments outside strings
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif text.startswith("//", i):
            i = text.find("\n", i)
            i = n if i < 0 else i
            continue
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        else:
            out.append(c)
        i += 1
    try:
        data = json.loads(re.sub(r",(\s*[}\]])", r"\1", "".join(out)))
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def package_name(spec: str) -> str | None:
    """npm package name of a bare specifier, or None when it is local/virtual."""
    if spec.startswith((".", "/", "@/", "~", "#", "$", "\0")) or re.match(r"^[\w+-]+:", spec):
        return None
    parts = spec.split("/")
    name = "/".join(parts[:2]) if spec.startswith("@") else parts[0]
    if spec.startswith("@") and (len(parts) < 2 or not parts[1]):
        return None
    # `pkg@1.2.3` is a bundler alias for the pinned package (generated UI kits use it)
    return re.sub(r"(?<=.)@[\w.^~<>=|-]+$", "", name) or None


def walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in PRUNE]
        for f in filenames:
            yield Path(dirpath) / f


def declared(root: Path, files: list[Path]) -> set[str]:
    names: set[str] = set()
    for p in files:
        if p.name != "package.json":
            continue
        data = load_jsonc(p)
        if isinstance(data.get("name"), str):
            names.add(data["name"])  # self-reference and workspace packages
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            deps = data.get(key)
            if isinstance(deps, dict):
                names.update(deps)
    return names


def local_names(root: Path, files: list[Path]) -> set[str]:
    """Names that resolve to the project itself: aliases and top-level folders."""
    names: set[str] = set()
    bases = {root, root / "src"}
    for p in files:
        if p.name in ("tsconfig.json", "jsconfig.json") or re.match(r"^tsconfig\..*\.json$", p.name):
            opts = load_jsonc(p).get("compilerOptions") or {}
            if isinstance(opts.get("paths"), dict):
                names.update(k.rstrip("*").rstrip("/") for k in opts["paths"])
            if isinstance(opts.get("baseUrl"), str):
                bases.add((p.parent / opts["baseUrl"]).resolve())
        elif CONFIG_RE.match(p.name):
            try:
                text = BLOCK_COMMENT.sub("", p.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            for rx in ALIAS_KEYS:
                names.update(m.rstrip("/") for m in rx.findall(text))
    for b in bases:
        if b.is_dir():
            for child in b.iterdir():
                names.add(child.name.split(".")[0] if child.is_file() else child.name)
    names.discard("")
    return names


def is_local(spec: str, aliases: set[str]) -> bool:
    return any(spec == a or spec.startswith(a + "/") for a in aliases)


def find_undeclared(root: Path, builtins: set[str]) -> list[tuple[str, int, str]]:
    files = list(walk(root))
    deps = declared(root, files)
    aliases = local_names(root, files)
    hits = []
    for p in files:
        if p.suffix not in EXTS or p.name.endswith(".d.ts") or ".example." in p.name:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        code = LINE_COMMENT.sub("", BLOCK_COMMENT.sub(lambda m: "\n" * m.group().count("\n"), text))
        for rx in SPECIFIERS:
            for m in rx.finditer(code):
                spec = m.group(1)
                name = package_name(spec)
                if not name or name in deps or name in builtins or is_local(spec, aliases):
                    continue
                if name.startswith("node:") or name.split("/")[0] in builtins:
                    continue
                line = code.count("\n", 0, m.start(1)) + 1
                hits.append((str(p.relative_to(root)), line, name))
    return sorted(set(hits))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=".")
    a = ap.parse_args()
    root = Path(a.dir).resolve()
    if not (root / "package.json").is_file():
        print(f"::error title=[VERIFY] Imports::no package.json in {a.dir}")
        return 1
    hits = find_undeclared(root, node_builtins())
    for path, line, name in hits[:50]:
        print(f"::error file={os.path.normpath(os.path.join(a.dir, path))},line={line},title=[VERIFY] Undeclared import::"
              f"'{name}' is imported but not listed in package.json. Add it, or change the import "
              f"to the package that replaced it.")
    if len(hits) > 50:
        print(f"::error title=[VERIFY] Undeclared import::{len(hits) - 50} more not shown")
    if hits:
        print("undeclared: " + ", ".join(sorted({h[2] for h in hits})))
        return 1
    print("every imported package is declared in package.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
