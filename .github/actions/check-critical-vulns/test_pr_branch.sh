#!/usr/bin/env bash
# Tests for PR-branch verification in action.yml's `check` step: which lockfile an npm alert
# is checked against, and when it clears. A fake `curl` serves one alert and the files of a
# fake PR head; `npx semver` is the real one. Needs bash 4+, jq, python3 with PyYAML, npx.
# Run: bash test_pr_branch.sh
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
python3 -c "import yaml,sys; a=yaml.safe_load(open(sys.argv[1]))
print([s for s in a['runs']['steps'] if s.get('id') == 'check'][0]['run'])" "$here/action.yml" > "$work/check.sh"

mkdir -p "$work/bin"
cat > "$work/bin/curl" <<'EOF'
#!/usr/bin/env bash
# Fake curl: the alerts endpoint returns $FAKE_ALERTS; contents/<path> serves $FAKE_HEAD/<path> or 404.
out=/dev/null hdr="" url=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    -o) out="$2"; shift 2 ;;
    -D) hdr="$2"; shift 2 ;;
    -w|-H|--max-time|--retry) shift 2 ;;
    -*) shift ;;
    *) url="$1"; shift ;;
  esac
done
[[ -n "$hdr" ]] && : > "$hdr"
case "$url" in
  */dependabot/alerts*) cat "$FAKE_ALERTS" > "$out"; printf 200 ;;
  */contents/*)
    path="${url#*/contents/}"; path="${path%%\?*}"
    if [[ -f "$FAKE_HEAD/$path" ]]; then
      jq -n --arg c "$(base64 < "$FAKE_HEAD/$path" | tr -d '\n')" '{type:"file",encoding:"base64",content:$c}' > "$out"; printf 200
    else
      printf 404
    fi ;;
  *) printf 500 ;;
esac
EOF
chmod +x "$work/bin/curl"

yarn_lock() { printf '# yarn lockfile v1\n\nvite@^6.0.0:\n  version "%s"\n  resolved "https://registry.yarnpkg.com/vite/-/vite-%s.tgz"\n\n' "$1" "$1"; }
npm_lock() { jq -n --arg v "$1" '{lockfileVersion:3, packages:{"node_modules/vite":{version:$v}}}'; }

# case <name> <manifest_path> <want exit> <want text>; files of the PR head are in $work/head
case_() {
  jq -n --arg m "$2" '[{number:1, html_url:"https://x/1", dependency:{manifest_path:$m, package:{name:"vite", ecosystem:"npm"}},
    security_vulnerability:{vulnerable_version_range:">= 6.0.0, < 6.4.6"}, security_advisory:{ghsa_id:"GHSA-test", severity:"critical"}}]' > "$work/alerts.json"
  local rc=0 out
  out="$(PATH="$work/bin:$PATH" FAKE_ALERTS="$work/alerts.json" FAKE_HEAD="$work/head" EVENT_NAME=pull_request \
    REPOSITORY=o/r PR_HEAD_SHA=abc DEPENDABOT_TOKEN=t GITHUB_READ_TOKEN=t GITHUB_RUN_ID=1 GITHUB_ACTION_PATH="$here" \
    RUNNER_TEMP="$work" GITHUB_ENV="$work/env" GITHUB_OUTPUT="$work/out" GITHUB_STEP_SUMMARY="$work/sum" \
    bash "$work/check.sh" 2>&1)" || rc=$?
  if [[ "$rc" == "$3" ]] && grep -q -- "$4" <<< "$out"; then echo "ok $1"; else echo "FAIL $1 (exit $rc, want $3, text '$4'):"; echo "$out"; exit 1; fi
  rm -rf -- "$work/head"
}

mkdir -p "$work/head/web"; yarn_lock 6.4.6 > "$work/head/web/yarn.lock"; echo '{}' > "$work/head/web/package.json"
case_ pkgjson_alert_yarn_lock_patched web/package.json 0 "resolved in this PR"

mkdir -p "$work/head"; yarn_lock 6.3.0 > "$work/head/yarn.lock"; echo '{}' > "$work/head/package.json"
case_ pkgjson_alert_yarn_lock_vulnerable package.json 1 "still open"

mkdir -p "$work/head"; npm_lock 6.4.6 > "$work/head/package-lock.json"; echo '{}' > "$work/head/package.json"
case_ pkgjson_alert_npm_lock_patched package.json 0 "resolved in this PR"

mkdir -p "$work/head"; npm_lock 6.4.6 > "$work/head/package-lock.json"; yarn_lock 6.3.0 > "$work/head/yarn.lock"; echo '{}' > "$work/head/package.json"
case_ pkgjson_alert_both_lockfiles_blocks package.json 1 "can't tell which one installs"

mkdir -p "$work/head"; echo '{}' > "$work/head/package.json"
case_ pkgjson_alert_no_lockfile_blocks package.json 1 "could not read"

mkdir -p "$work/head"; yarn_lock 6.4.6 > "$work/head/yarn.lock"
case_ yarn_lock_alert_patched yarn.lock 0 "resolved in this PR"
