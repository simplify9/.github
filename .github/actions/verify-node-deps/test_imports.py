import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import imports  # noqa: E402

BUILTINS = {"fs", "path", "fs/promises"}


class ImportsTests(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.root = Path(self._t.name)
        self.addCleanup(self._t.cleanup)
        self.write("package.json", json.dumps({
            "name": "app", "dependencies": {"react": "^18", "motion": "^12"},
            "devDependencies": {"lodash": "^4", "@scope/kit": "^1"}}))

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def names(self):
        return sorted({h[2] for h in imports.find_undeclared(self.root, BUILTINS)})

    def test_incomplete_swap_is_caught(self):
        self.write("src/a.tsx", "import { motion } from 'framer-motion'\nimport type { Variants } from \"framer-motion\";\n")
        self.assertEqual(self.names(), ["framer-motion"])

    def test_declared_builtin_and_local_pass(self):
        self.write("src/utils/x.ts", "export const x = 1\n")
        self.write("src/a.ts", "\n".join([
            "import React from 'react'", "import { m } from 'motion/react'", "import fs from 'node:fs'",
            "import { readFile } from 'fs/promises'", "import x from './utils/x'", "import y from '@/utils/x'",
            "import z from 'utils/x'", "import k from '@scope/kit/sub'", "import _ from 'lodash'",
            "import app from 'app/thing'", "import v from 'virtual:pwa-register'", "import h from '#imports'",
        ]) + "\n")
        self.assertEqual(self.names(), [])

    def test_require_dynamic_reexport_multiline(self):
        self.write("src/a.js", "const a = require('left-pad')\nconst b = await import('chalk')\n"
                               "export { c } from 'zod'\nimport {\n  d,\n  e,\n} from 'yup'\nimport 'side-effect'\n")
        self.assertEqual(self.names(), ["chalk", "left-pad", "side-effect", "yup", "zod"])

    def test_comments_examples_and_dts_ignored(self):
        self.write("src/a.ts", "// import a from 'gone'\n/* import b from 'gone2' */\nexport {}\n")
        self.write("src/admin/vite.config.example.ts", "import { mergeConfig } from 'vite'\n")
        self.write("src/types.d.ts", "import x from 'untyped'\n")
        self.write("node_modules/dep/index.js", "require('whatever')\n")
        self.assertEqual(self.names(), [])

    def test_tsconfig_paths_and_vite_alias(self):
        self.write("tsconfig.json", '{\n // comment\n "compilerOptions": {"paths": {"@app/*": ["./src/*"],},},\n}\n')
        self.write("vite.config.ts", "export default { resolve: { alias: { '@ui': path.resolve(__dirname, 'src/ui') } } }\n")
        self.write("src/a.ts", "import a from '@app/x'\nimport b from '@ui/button'\n")
        self.assertEqual(self.names(), [])

    def test_versioned_alias_counts_as_package(self):
        self.write("src/a.ts", "import * as R from '@scope/kit@1.2.3'\nimport { C } from 'cmdk@1.1.1'\n")
        self.assertEqual(self.names(), ["cmdk"])


if __name__ == "__main__":
    unittest.main()
