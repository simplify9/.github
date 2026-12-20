# Simplify9 `.github` Repository — Agent Instructions

This repository is the **organization-wide shared CI/CD library** for Simplify9. It contains reusable GitHub Actions workflows, composite actions, and org workflow-templates. No application code lives here.

---

## Repository Layout

```
.github/                    <- workspace root (README.md, AGENTS.md, CLAUDE.md live here)
├── .github/
│   ├── workflows/          <- reusable workflows  (workflow_call triggers)
│   └── actions/            <- composite actions    (uses: in steps)
├── workflow-templates/     <- org starter templates surfaced in GitHub's "New workflow" UI
├── renovate/               <- org Renovate presets (default + per-stack + dev-tools; validate with renovate/validate.sh)
├── scripts/fleet/          <- maintainer audits + deps_health.py fleet metrics (run locally, not from CI; read-only gh)
├── scripts/strapi-fixture/ <- strapi_fixture.py: sanitized Strapi fixture maker (DevOps, Docker; tested by test_strapi_fixture.py, FIXTURE_DOCKER_TEST=1 for the Postgres cases); cluster-dump.sh streams a read-only dump via a temp pod (test_cluster_dump.sh)
├── starters/               <- copyable test starters per stack (generic: no client names); web-playwright = verify's web e2e journeys + external-request guard; dotnet-integration = WebApplicationFactory + Testcontainers Postgres 17 + test-only JWT key; react-native-maestro = flows, Mockoon mocks, inline-env wiring; flutter-integration-test = journeys with DI fakes or Mockoon
└── profile/README.md       <- org profile page
```

`scripts/fleet/audit_template_permissions.py` (offline) checks that every template grants what its reusable workflow requests; `scripts/fleet/audit_caller_permissions.py <workflow>` (needs `gh`) checks that every org caller still starts after a `permissions:` change. For `verify.yml` both also fail a caller that can leave a PR without `verify / result` (a job `if:` or a `pull_request` paths filter: GitHub judges a required check by the newest run, so a run without it blocks merging; `test_required_check_gaps.py`). Both exit 1 on any failure. A caller change that adds, skips or splits runs is proven by the PR's `mergeStateStatus` after each event (edit, retarget, push), not by the check list alone.

Every file in `.github/workflows/` is a **reusable workflow** — it has `on: workflow_call:` (and occasionally `on: workflow_dispatch:`) and is never run standalone. Every directory in `.github/actions/` is a **composite action** with its own `action.yml`, except the script-only helpers `verify-secret-scan`, `verify-netblock`, `verify-mocks` and `verify-emulator`, which other actions call by path. Every file in `workflow-templates/` is a thin starter caller (paired with a `.properties.json` metadata sidecar) that GitHub offers when a user clicks "New workflow" in an org repo.

---

## How Callers Reference This Repo

From any repo in the `simplify9` org:

```yaml
# Reusable workflow
uses: simplify9/.github/.github/workflows/<name>.yml@main

# Composite action (inside a step)
uses: simplify9/.github/.github/actions/<name>@main
```

Always use `@main`. Never use a SHA pin or version tag — this repo has no release tags. Note the doubled `.github/.github/` path segment (the repo is named `.github`, and the workflows live in its `.github/` directory).

---

## Architecture: Two-Layer Pattern

```
Caller workflow
    └── reusable workflow (workflows/*.yml)
            ├── composite action (actions/determine-semver)
            ├── composite action (actions/docker-build-push)
            ├── composite action (actions/helm-generic | helm-deploy)
            └── composite action (actions/write-job-summary)
```

Composite actions are the smallest units of work. Reusable workflows orchestrate jobs and call composite actions. Callers only call reusable workflows (never composite actions directly, except for simple utility actions like `determine-semver` or `tag-github-origin`). Every reusable workflow references the composite actions through the **external** `simplify9/.github/.github/actions/<name>@main` path — not local `./.github/actions/...` paths — so a workflow run always uses the actions as published on `main`.

---

## Pinned Action Versions

**Do not change these without a full compatibility audit.** These are the versions currently used by `uses:` references across this repo:

| Action | Version | Notes |
|---|---|---|
| `actions/checkout` | `@v7` | |
| `actions/setup-node` | `@v7` | |
| `actions/setup-dotnet` | `@v6` | `dotnet-build` action |
| `actions/setup-java` | `@v6.0.1` | Exact patch pin (Android + Flutter Android); Dependabot's minor/patch group bumps it |
| `actions/upload-artifact` | `@v7` | |
| `actions/download-artifact` | `@v8` | Always download by `name:`, never by `artifact-ids:` |
| `actions/cache` | `@v6` | Inputs identical to v4/v5; node24, needs runner >= 2.327.1 (hosted runners and the org runners qualify) |
| `azure/setup-helm` | `@v5` | Installs latest stable Helm unless a version is pinned |
| `azure/setup-kubectl` | `@v5` | |
| `docker/setup-buildx-action` | `@v4` | |
| `docker/setup-qemu-action` | `@v4` | Multi-platform builds |
| `docker/login-action` | `@v4` | |
| `docker/metadata-action` | `@v6` | |
| `docker/build-push-action` | `@v7` | |
| `cloudflare/wrangler-action` | `@v4` | Used for all Cloudflare Workers deploys (`command: deploy`). Deployment URL is the `deployment-url` output |
| `gradle/actions/setup-gradle` | `@v5` | **Pinned to v5.** Do NOT use `gradle/gradle-build-action` (archived). v6.x is not adopted — stay on v5 |
| `ruby/setup-ruby` | `@v1` | iOS: Ruby/Bundler-managed CocoaPods (`bundler-cache`) |
| `subosito/flutter-action` | `@v2` | Flutter SDK setup (verify and the Flutter iOS/Android workflows). Version from `verify-flutter-version`: the `flutter-version` input, else the exact `environment.flutter` in `pubspec.yaml`, else `3.x` |
| `maxim-lobanov/setup-xcode` | `@v1` | iOS Xcode version selection |
| `apple-actions/upload-testflight-build` | `@v5` | iOS TestFlight upload (App Store Connect API) — runs on `ubuntu-latest` |
| `dependabot/fetch-metadata` | `@v3` | Reads Dependabot PR metadata (`update-type`, `package-ecosystem`) for the auto-merge template. v3.1.0 also fixed `update-type` incorrectly returning `null` for some Composer/Terraform/pip PRs with non-standard commit prefixes |
| `r0adkll/upload-google-play` | `@v1` | Android Google Play upload |

**Helm / kubectl CLI versions:** the composite actions (`helm-deploy`, `helm-deploy-s9generic`, `helm-package-push`) default their `helm-version` / `kubectl-version` inputs to `latest`. Some reusable workflows pin a specific CLI: `helm-deploy-values.yml` defaults Helm `v4.2.0` / kubectl `v1.33.0`; `gateway-chart-cicd.yml` defaults Helm `v4.2.2`. There is no single global CLI pin — check the specific workflow/action input.

> **`actions/checkout@v7` gotcha — stray `.claude/worktrees` gitlink (consumer-repo issue, not ours).** If a caller reports checkout failing at the "Removing auth" / submodule-cleanup step with `fatal: No url found for submodule path '.claude/worktrees/agent-...' in .gitmodules` (exit code 128), **do not touch any workflow or action here** — the reusable pipeline is fine. The consumer repo accidentally committed a Claude Code worktree under `.claude/worktrees/`; since that dir has its own `.git`, git stored it as a `160000` gitlink with no `.gitmodules` entry, and checkout's `git submodule foreach --recursive` teardown chokes on it. It surfaces on whichever job checks out first (usually versioning). Fix is in the caller repo: `git rm --cached -r .claude/worktrees`, add `.claude/` to `.gitignore`, commit, push (repeat per affected branch); verify with `git ls-files -s | grep 160000` returning nothing. See the README Troubleshooting section for the full caller-facing writeup.

---

## Conventions — Must Follow for Every Change

### Composite Actions
- File: `.github/actions/<name>/action.yml`
- `runs.using: "composite"` always — **all 20 actions in this repo are composite**; none are Docker- or JavaScript-based
- Every `run:` step must have `shell: bash`
- Every input must have `description:` and a sensible `default:` (or `required: true`)
- Outputs must have a `value:` expression pointing to a step output
- Keep heavy logic in a sibling script only when it is genuinely large or shared — currently only `gateway-onboard/onboard.sh` (cluster-mutating) and `gateway-routing/render.sh` (pure value rendering) do this; every other action keeps its logic inline in `action.yml`

### Reusable Workflows
- File: `.github/workflows/<name>.yml`
- Must have `on: workflow_call:` as the primary trigger
- All inputs must have `description:`, `type:`, and `required:` set explicitly
- Secrets are declared under `on.workflow_call.secrets:` — never passed as inputs
- **Every Linux job uses runs-on: ${{ vars.S9_RUNNER || vars.S9_HOSTED_RUNNER || 'ubuntu-24.04' }}** (Android build jobs: S9_RUNNER_ANDROID, after an explicit ubuntu-runner input). This is how the organisation routes enrolled repositories to self-hosted runners. Never name a runner pool, cluster or address in this public repository.
- **A self-hosted runner may set `S9_METRO_MAX_WORKERS`**; verify's react-native `bundle` step then passes it as `react-native bundle --max-workers`. Metro sizes its worker pools from the machine's cores (~75%), so a job that gets a slice of a 12-thread machine otherwise starts 8 workers in its share of the memory. Unset on GitHub-hosted runners: nothing changes there. Same pattern as `S9_BUILDKIT_ENDPOINT` in docker-build-push.
- Branch-to-environment mapping is **not** done with `if:` checks on `github.ref` inside these workflows. Instead it is delegated to `determine-semver` via `release-branch: ${{ github.event.repository.default_branch }}`: a build on the default branch produces a clean release version + git tag; any other branch produces a qualified prerelease tag (`x.y.z-<branch>.<run>`) and is not treated as a release. Caller workflows / templates do the per-branch gating with `if: github.ref_name == '...'` and choose the GitHub Environment.
- **A verify change that adds a check or changes what is tested re-verifies the fleet the same day.** A new rung, a new tool or version, a different Node: after merge, dispatch `verify.yml` on every enrolled repo's Renovate target branch (the repos `scripts/fleet/audit_caller_permissions.py .github/workflows/verify.yml` lists) and treat every red, a cancelled or timed-out job included, as found by the change until proven otherwise. Code merged under the old verify is otherwise checked only when the next PR lands: #229 moved verify to the repo's own Node without that sweep, and a repo already on Node 26 could not pass its e2e browser install for six days, until a developer's PR hit it. Mobile stacks (macOS runners) may rely on their weekly lock file refresh instead, which runs the full ladder.
- **Widening a job's `permissions:` is a breaking change for callers.** A called workflow can only downgrade the caller's token; if any nested job requests a scope above the caller's grant, GitHub rejects the whole run before any job starts. Every current caller pins an explicit workflow-level `permissions:` block, so unlisted scopes are `none` for them. Before merging a scope increase, run `scripts/fleet/audit_caller_permissions.py .github/workflows/<name>.yml` (it reads the requests from the file, scans every org caller on `main`/`develop`/`staging`, and exits 1 if any caller would fail to start), roll the new grant out to callers first, re-run until it reports 0, then merge. Narrowing permissions is always safe
- Deploy jobs bind to a GitHub Environment via a `deploy-environment` / `release-environment` / `gh-environment` input (use environment protection rules for approvals), and where a deploy is optional it is gated by a boolean (`deploy: false` in `reusable-service-cicd.yml`) or by leaving the environment input empty

### Secrets vs Inputs for Helm
This is a critical pattern. **Never mix Helm config and secrets in a single parameter:**

| Parameter | Helm flag | Used for |
|---|---|---|
| `helm-set-values` (workflow input) | `--set` | Non-sensitive config: replicas, ingress, environment label |
| `helm-set-secret-values` (workflow secret) | `--set-string` | Secrets: DB connection strings, API keys, anything with special characters |

Use `--set-string` for secrets because it bypasses Helm type coercion / shell parsing and prevents `SSL:`, `=`, or `//` characters from causing failures. At the composite-action layer the secret input is `secret_set_values` (`helm-generic`, snake_case) or `secret-set-string-values` (`helm-deploy` / `helm-deploy-s9generic`, kebab-case).

### Artifact Upload/Download Pairing
When adding upload/download artifact pairs (e.g. mobile build -> release jobs):
- Always use a matching `name:` input — never `artifact-ids:`
- Upload with `actions/upload-artifact@v7`, download with `actions/download-artifact@v8`
- Set `retention-days: 1` for build artifacts not needed beyond the pipeline run

### Versioning
All Docker/Helm/NuGet versioning flows through `actions/determine-semver`:
- Inputs `major` + `minor`; reads git tags matching `major.minor.*` and auto-increments the patch from the highest match
- Output `version` is always a clean `x.y.z` (no `v` prefix); output `git-tag` is clean on the release branch and qualified (`x.y.z-<branch>.<run>`) elsewhere; output `is-release` is `'true'`/`'false'`
- After a successful deploy/publish, `tag-github-origin` creates the tag via the GitHub REST API (no checkout needed), so the next run increments from it

### Log Output Standards

Every composite action **must** follow the 4-pillar log output framework. This applies to all new actions and any modification to existing ones.

**Emitted output is ASCII-only.** Everything a run prints to stdout, every `::notice` / `::warning` / `::error` title and message, every `::group::` title, and everything written to `$GITHUB_STEP_SUMMARY` contains no emoji, no Unicode arrows, and no em or en dashes. Use `-` as a separator and `->` where an arrow is meaningful. GitHub already renders its own severity iconography for annotations and its own pass/fail iconography for jobs and steps; duplicating that inside the message is redundant decoration. Plain-text logs are consumed by terminals, log shippers, `grep`, and clipboard paste into issues, and ASCII is the only encoding all of those handle identically.

**4 Pillars:**
1. **Meaningful and context-aware** — emit a `::notice::` announcement on the first step with key input values
2. **Checkpoint-driven** — wrap each critical operation in `::group::`/`::endgroup::`, track status in **namespaced** `<PREFIX>_CP{N}_STATUS` env vars (e.g. `DOCKER_CP1_STATUS`, `HELM_DEPLOY_CP2_STATUS`). Never use bare `CHECKPOINT_N_STATUS` in a composite action — see the namespacing rule below
3. **Systematically consistent** — use the canonical tag and status vocabulary below
4. **Summarised** — write a structured section to `$GITHUB_STEP_SUMMARY`. Reusable workflows do this through the shared **`write-job-summary`** composite action (inputs: `title`, `status` = `${{ job.status }}`, optional `details`); composite actions append their own summary table in an `if: always()` final step

**Canonical domain tags:**

| Domain | Tag |
|--------|-----|
| Docker | `[DOCKER]` |
| Helm / Kubernetes | `[HELM]` |
| Gateway API | `[GATEWAY]` |
| .NET / NuGet | `[DOTNET]` |
| Cloudflare Workers | `[CF-WORKERS]` |
| iOS | `[IOS]` |
| Android | `[ANDROID]` |
| Versioning / Tagging | `[VERSION]` |
| Code Signing | `[SIGN]` |
| Vulnerability gate | `[VULN-GATE]` |
| React Native contract | `[RN-CONTRACT]` |
| Job summary | `[SUMMARY]` |
| Dependabot auto-merge | `[AUTO-MERGE]` |

**Canonical status vocabulary** — bare uppercase words, no glyphs:

| State | Token |
|-------|-------|
| Checkpoint initialised, not yet run | `PENDING` |
| Checkpoint completed successfully | `PASSED` |
| Checkpoint failed | `FAILED` |
| Step deliberately not run | `SKIPPED` |
| Job failed before reaching this checkpoint | `NOT REACHED` |
| Job-level success (`write-job-summary`) | `SUCCESS` |
| Operation-level success in a summary table | `SUCCEEDED` |

**Step template for a composite action:**

```yaml
steps:
  # 1. Announce (first step — always runs)
  - name: Announce <action>
    shell: bash
    run: |
      echo "::notice title=[DOMAIN] Action Name::key: ${{ inputs.key }}"
      # <PREFIX> = a short, action-specific prefix (e.g. DOCKER, HELM_DEPLOY, CF_DOMAIN)
      echo "<PREFIX>_CP1_STATUS=PENDING" >> "$GITHUB_ENV"
      echo "<PREFIX>_CP2_STATUS=PENDING" >> "$GITHUB_ENV"

  # 2. Existing work step — wrap with group, set status at end
  - name: Do the work
    shell: bash
    run: |
      echo "::group::[CHECKPOINT 1/2] Step Name"
      # ... existing commands ...
      echo "<PREFIX>_CP1_STATUS=PASSED" >> "$GITHUB_ENV"
      echo "::endgroup::"

  # 3. For uses: steps — add a confirm step immediately after
  - uses: some/action@v1
  - name: Confirm step complete
    shell: bash
    run: |
      echo "<PREFIX>_CP2_STATUS=PASSED" >> "$GITHUB_ENV"

  # 4. Failure report (before summary)
  - name: Report failure
    if: failure()
    shell: bash
    run: |
      echo "::error title=[DOMAIN] Action failed::context. Checkpoints - 1) Name: ${<PREFIX>_CP1_STATUS:-NOT REACHED} | 2) Name: ${<PREFIX>_CP2_STATUS:-NOT REACHED}."

  # 5. Summary (always last, always runs)
  - name: Write action summary
    if: always()
    shell: bash
    run: |
      EOF=$(dd if=/dev/urandom bs=15 count=1 status=none | base64)
      cat >> "$GITHUB_STEP_SUMMARY" << "$EOF"
      ## Action Title

      | Field | Value |
      |-------|-------|
      | Key input | ${{ inputs.key }} |
      | Triggered by | ${{ github.actor }} |

      ## Checkpoint Summary

      | # | Checkpoint | Status |
      |---|------------|--------|
      | 1 | Step One | ${<PREFIX>_CP1_STATUS:-NOT REACHED} |
      | 2 | Step Two | ${<PREFIX>_CP2_STATUS:-NOT REACHED} |
      $EOF
```

**Rules:**
- **No emoji anywhere in emitted output.** Do not reintroduce a glyph vocabulary. Severity is carried by the workflow command (`::error` / `::warning` / `::notice`), and outcome is carried by the status token
- **Namespace checkpoint env vars per action** — use `<PREFIX>_CP{N}_STATUS` (e.g. `DOCKER_CP1_STATUS`), never bare `CHECKPOINT_N_STATUS`. A composite action's `>> "$GITHUB_ENV"` writes leak into the **caller's** job environment, so a bare `CHECKPOINT_1_STATUS` silently overwrites the calling workflow's (and sibling actions') same-named checkpoints, corrupting their failure reports and summaries. The prefix must be unique per action (e.g. `IOS_CERT` vs `IOS_PROFILE`, `HELM_DEPLOY` vs `HELM_PKG`) so two actions in one job can't collide either
- Use `EOF=$(dd if=/dev/urandom bs=15 count=1 status=none | base64)` for the heredoc delimiter — never a fixed string like `EOF` which can collide with step output
- `<PREFIX>_CP{N}_STATUS` defaults to `SKIPPED` (not `PENDING`) when the step is always skipped (e.g. optional `if:` steps that never run in most call sites)
- Never emit an empty annotation title (`title=::`) — if a tag is removed, remove the `title=` key with it
- Do not add checkpoints for trivial one-liner steps (masking, `mkdir`, `chmod`) — only for operations that can meaningfully fail independently

## Deployment Infrastructure

- **Kubernetes**: DigitalOcean managed cluster
- **Ingress/Gateway**: Cilium Gateway API and classic ingress-nginx coexist; `reusable-service-cicd.yml` and `generic-gateway-helm-template.yml` select between them with `routing-mode`
- **Helm chart registry**: ChartMuseum at `https://charts.sf9.io` **and** GHCR as an OCI registry (`oci://ghcr.io/...`). `reusable-service-cicd.yml` publishes to `github-oci`, `chartmuseum`, or `both`
- **Default generic charts**: `s9genericchart` (ingress-nginx pipeline, `generic-chart-helm.yml`) and `s9genericchart-v2` (gateway pipeline, `generic-gateway-helm-template.yml`) from `https://charts.sf9.io`
- **Container registry**: `ghcr.io` (default for most workflows), `docker.io`, or `registry.digitalocean.com/<namespace>`
- **kubeconfig**: passed as a base64-encoded (or raw-YAML) secret — `kubeconfig` for ingress, `kubeconfig-gateway` for the gateway routing-mode in `reusable-service-cicd.yml`

---

## Workflow Reference

All fourteen workflows live in `.github/workflows/`. (When in doubt, `ls .github/workflows` is the source of truth — this table is maintained, not generated.)

### Frontend / Cloudflare

| Workflow | Purpose | Key inputs |
|---|---|---|
| `next-cloudflare-worker.yaml` | Next.js (OpenNext adapter) -> Cloudflare Workers | `project_name`, `environment`, `route`, `package_manager`, `opennextjs_version` |
| `vite-cloudflare-worker.yml` | Vite SPA -> Cloudflare Workers static assets (native SPA routing, no Worker script) | `project_name`, `environment`, `route` (required), `assets_dir` |

Both call `generate-wrangler-config` to produce `wrangler.toml` dynamically, and `write-job-summary`.

Both workflows' deploy jobs can install private `@simplify9/*` npm packages from GitHub Packages with the built-in token, identically: each requests `contents: read, packages: read`, exports `GITHUB_TOKEN` **job-wide** (Yarn 1 expands `${GITHUB_TOKEN}` in `.npmrc` on *every* invocation — setup-node's `yarn cache dir`, install, lint, build, and wrangler-action's `yarn wrangler` — and aborts with `Failed to replace env in config` if it is unset, so a per-step env is not enough), and writes a job-scoped user npmrc (`NPM_CONFIG_USERCONFIG`) holding the `//npm.pkg.github.com/:_authToken=${GITHUB_TOKEN}` **placeholder**, so a repo `.npmrc` with only the scope line works. Callers must grant `packages: read`; each consuming repo needs Read under the package's **Manage Actions access**. Keep the two workflows' deploy jobs in lockstep when changing this.

### Service / Backend (Docker + Helm -> Kubernetes)

| Workflow | Purpose | Key inputs |
|---|---|---|
| `reusable-service-cicd.yml` | Consolidated pipeline: semver -> optional NuGet -> Docker -> publish chart (`github-oci` / `chartmuseum` / `both`) -> optional deploy (`ingress-nginx` or `gateway-api`) -> tag | `chart-name` (required), `chart-publish-method`, `deploy`, `routing-mode` |
| `generic-chart-helm.yml` | Full CI/CD deploying `s9genericchart` over **ingress-nginx**, with optional EF Core migration init Job; tags after a successful deploy | `app-name`, `namespace`, `ingress-hosts`, `init-job-image` |
| `generic-gateway-helm-template.yml` | Gateway-first CI/CD deploying `s9genericchart-v2` behind the **Cilium Gateway API** (auto-onboards listeners + cert-manager Certificates); supports `gateway`/`ingress`/`dual` | `app-name`, `gateway-hostnames`, `routing-mode`, `gateway-section-names` |
| `helm-deploy-values.yml` | Deploy-only: deploys an already-published chart from a ChartMuseum-style repo using a caller values file (no build/package/tag) | `release-name`, `chart-name`, `chart-repo`, `namespace`, `values-file` |

### .NET Library (NuGet only)

| Workflow | Purpose | Key inputs |
|---|---|---|
| `reusable-nuget-publish.yml` | Library repos with no Dockerfile/chart: semver -> critical-vuln gate (release only) -> build/optional test -> pack + push -> tag. The package is pushed with `determine-semver`'s `git-tag`, so non-default branches publish a prerelease, never a stable version | `nuget-projects` (required), `major-version`, `minor-version`, `run-tests` (boolean) |

Never point a NuGet-only library at `reusable-service-cicd.yml`: its `ci` job (Docker + Helm) fails without a Dockerfile/chart, `tag` is skipped, and every later run recomputes the same version, which `dotnet-pack-push`'s `--skip-duplicate` silently no-ops, so nothing new ever ships.

### Helm Chart Development

| Workflow | Purpose |
|---|---|
| `gateway-chart-cicd.yml` | CI/CD for a Cilium Gateway API-aware Helm chart: compute SemVer -> `helm lint --strict` + routing/ConfigMap render assertions (via `yq`) -> package -> push to ChartMuseum -> tag origin |

### Mobile

| Workflow | Purpose | Key inputs |
|---|---|---|
| `ios-build.yml` | React Native / native iOS -> TestFlight. Builds + archives + exports on a macOS runner; uploads from `ubuntu-latest` via App Store Connect API | `workspace`, `scheme`, `release-environment`, `disable-release` |
| `android-build.yml` | React Native Android AAB -> Google Play | `app-id`, `gradle-task`, `version-code-offset`, `release-environment`, `disable-release` |
| `flutter-ios-build.yml` | Flutter iOS -> TestFlight. `flutter build ipa` on a macOS runner; uploads from `ubuntu-latest` via App Store Connect API. Major/minor from `marketing-prefix`; patch/build counters from `pubspec.yaml` + `run_number` | `macos-runner`, `xcode-version`, `marketing-prefix`, `app-slug`, `release-environment`, `disable-release` |
| `flutter-android-build.yml` | Flutter Android AAB -> Google Play. `flutter build appbundle` with `key.properties` signing | `app-id`, `app-slug`, `version-code-offset`, `release-environment`, `disable-release` |

All four mobile workflows have a `build` job that `needs: critical-vuln-gate` (a critical alert blocks the build itself, not just the release, so CI stops wasting a runner on a release that can't ship — `critical-vuln-gate`'s own `skipped` result, e.g. build-only runs, is explicitly allowed through) and a `release_with_environment` job gated by `if: release-environment != '' && !disable-release && needs.build.result == 'success' && (needs.critical-vuln-gate.result == 'success' || == 'skipped')`, bound to the named GitHub Environment. (Earlier revisions of `release_with_environment`'s `if` checked only the input flags — since any custom job `if` replaces GitHub's implicit success()-over-`needs` check, that meant a failed build or a failed gate would NOT actually block the TestFlight/Play Store upload; fixed 2026-07-12.) They use **marketplace** release actions (`apple-actions/upload-testflight-build@v5`, `r0adkll/upload-google-play@v1`) — there is **no** Docker-based upload action. The Flutter and RN iOS workflows both reuse `ios-install-cert` / `ios-install-profile` for signing; Flutter sets up the SDK with `subosito/flutter-action@v2`. Per-branch environment selection (e.g. `android-staging` vs `android-production`) is done by the caller template's `develop` / `production` jobs (triggered by `push` to `develop`/`main` or `workflow_dispatch`), gated on `github.ref_name`.

### Security

| Workflow | Purpose | Key inputs |
|---|---|---|
| `critical-vuln-gate.yml` | Thin `workflow_call` wrapper around `check-critical-vulns` — fails if the calling repo has an open critical-severity Dependabot alert. Called from the `critical-vuln-check` and `dependabot-auto-merge` workflow-templates, and embedded as an early job in every deploy/build reusable workflow. | none (secret: `dependabot-alerts-token`, required — see note below) |

> **`dependabot-alerts-token` — GITHUB_TOKEN does not work here.** Confirmed by live testing (2026-07-12): the Dependabot Alerts REST API rejects the ephemeral Actions `GITHUB_TOKEN` outright ("Resource not accessible by integration"), regardless of what `permissions:` are granted anywhere in the call chain. This gate requires a real Personal Access Token or GitHub App installation token with "Dependabot alerts: read", stored as the org secret `DEPENDABOT_ALERTS_TOKEN`. Every caller — including every one of the eleven reusable workflows this gate is embedded in — must explicitly forward it (`dependabot-alerts-token: ${{ secrets.dependabot-alerts-token }}` at each nesting level, ultimately sourced from `secrets.DEPENDABOT_ALERTS_TOKEN`), since custom secrets are never automatically available inside a called reusable workflow.

> **Vulnerability SLA (`check-critical-vulns`).** High alerts must clear within 30 days and medium within 90; critical blocks immediately and low only reports. Default `sla-mode: warn` (annotations + summary); enforcement is switched org-wide by changing the `sla-mode` default in `.github/actions/check-critical-vulns/action.yml` from `warn` to `enforce` (a one-line PR; every caller uses the action's default, and a workflow calling the action directly may also pass `sla-mode`). The build-time gate only runs on default-branch builds, so `develop` deploys are never blocked. In enforce mode an unreachable alerts API fails the step rather than passing silently.

### React Native PR gate

| Workflow | Purpose | Key inputs |
|---|---|---|
| `react-native-contract-gate.yml` | Thin `workflow_call` wrapper around `check-react-native-contract`, producing the single check `rn-contract / check` (mark it **required** on the branch Dependabot targets, usually `develop`). Fails a PR when the resolved `react` doesn't exactly match the version `react-native`'s bundled renderer requires, or when `react` is duplicated in the tree — a runtime crash that type-check, lint, jest and Metro bundling all miss. Called from the `react-native-contract-check` template. `contents: read` only; no secrets. | `working-directory` (default `.`), `fail-on-unknown` (default `true`, fail closed), `runner` (default `ubuntu-latest`) |
| `verify.yml` | Skeleton of the single required check `verify / result`. Full ladder for `workflow_dispatch`, PRs into the default branch, PRs authored by `bot-login`, and human PRs that change journey or integration test files (`tests-probe` job: `tests_changed_from_list` in `scope.sh`; `.maestro/`, `e2e/`, `integration_test/`, a Playwright config, .NET test-project directories); any other human PR into develop/development/staging passes immediately (only `tests-probe` and `result` run). Jobs: `tests-probe` (the verify-plan action's `tests_changed`; NO job-level `if:`, guarded by `test_scope.sh`: a skipped ancestor skips every ladder below it, which passed Renovate PRs untested in #225; a failed probe fails `result`, never a silent pass), `plan`, `contract` (`verify-contract`), the `node` web ladder (always on the hosted runner for web: the network block needs iptables; install via `verify-web-install`, consistency via `verify-node-deps`, lint, typecheck, test, build, Workers dry run, then the repo's `test:e2e` through `verify-web-e2e` (network-blocked, Mockoon, evidence artifact `e2e-report` on failure, `network` step when it passed only with network access) or, before the contract deadline, the unblocked `verify-web-smoke` fallback; Node from the `verify-node-version` action (input, else `.nvmrc`/`.node-version`, else the first `FROM node:<N>` in a Dockerfile, else 24; `node_version.sh` tested by `test_node_version.sh`), and a no-push build of every Dockerfile/Dockerfile.* found by lowercased name (`docker`: `docker-build-push` for the first, `docker buildx build` for the rest); strapi runs install, consistency and docker only; job outputs `failed`/`warned`), the `dotnet` ladder (`dotnet-build` with tests off, `consistency` = `dotnet restore --force-evaluate` with NU1605/NU1608/NU1107/NU1603 as errors to catch one-csproj-bumped drift, `test` = `verify-dotnet-tests` kind unit, and a no-push `docker-build-push` build when a Dockerfile exists), the hosted `integration` job (`verify-dotnet-tests` kind integration: detect first, build only when a Testcontainers project exists; tolerated with `test` or `integration` in known-failing, deliberately not a NEW_STEPS id (`NEW_STEPS` entries are `<stack>:<id>:<own deadline>`, `*` = every stack; scope an id by stack whenever it already blocks elsewhere, because tolerance matches by step id); TRX artifact `integration-results`), the `docker-smoke` job (hosted; opt-in via an explicit `smoke-path`, which blocks via `repo_known_failing`; the on-by-default `/health` smoke for dotnet-service is PAUSED because the image runs with network access and would load committed connection strings: re-enable only with the container network-isolated; runs the image and curls the path), the `strapi` job (hosted runner; `install`, `build`, then the `strapi-rehearsal` action, which starts Postgres itself at the caller's `postgres-version`, else the fixture header's, else 17, and generates data with `seed.py` (tested by `test_seed.py`) when there is no fixture: boots HEAD on an empty database, or, when the PR diff changes an `"@strapi/` dependency in `package.json` (`strapi_changed` plan output), restores `ci/fixture.sql.gz`, boots the base commit from a git worktree, boots HEAD on the same database and requires `/_health` 204 and unchanged content-table row counts; before every boot `fixed_db_config` refuses a `config/database.*` with fixed host/user/password/database values, while a fixed schema (`config_schema`) is created and read (`REHEARSAL_SCHEMA`); `rehearse.sh` tested by `test_rehearse.sh`; `base_worktree` (no Git LFS smudge: CI has no LFS credentials) tested by `test_base_worktree_docker.sh`), the `react-native` ladder (`install`, `consistency`, `lint`, `typecheck`, `test`, `bundle`), `android` (debug build), `maestro` (skipped without an APK or `.maestro/smoke.yaml`; runs every `.maestro/` flow through `verify-maestro`, network-blocked, with a `network` step and the `maestro-report` artifact on failure), the `flutter` ladder (`install`, `analyze`, `test`, `build`), the hosted `flutter-e2e` job (`verify-flutter-e2e`, step `e2e` and `network`; skipped without `integration_test/`), the blocking `vuln-report` (`check-critical-vulns`, default-branch PRs only, in `result.needs` so an open critical alert the PR does not fix fails the check; not tolerable by `known-failing`, no `continue-on-error`; `evaluate.py` lists it in `META_JOBS`, so it never counts as a ladder job; no `!cancelled()` so it stays skipped when `plan` is skipped) and `result` (`if: always()`, `verify-result`: fails on any failed/cancelled needed job, a non-successful `plan` in full scope, or a full run whose stack ladder job did not run (`STACK_LADDERS` in `evaluate.py`, `STACK` env), except a lost emulator job whose step is still tolerated; uploads `verify-report`). `stack: infra` runs no ladder jobs. The `plan` job calls the `verify-plan` action (`scope.sh`, tested by `test_scope.sh`, which also guards the duplicated scope expression). | `stack` (required), `working-directory`, `known-failing`, `contract-deadline`, `bot-login`, `node-version`, `dotnet-version`, `java-version`, `flutter-version`, `smoke-path`, `docker-build-github-token`, `postgres-version`; secrets `dependabot-alerts-token`, `nuget-restore-token`. **`verify` installs and runs PR code with no deploy secrets**: every job is `contents: read` / `packages: read`, never add a deploy secret or write permission to it. Contract item ids live in `verify-contract/contract.py` (README lists them) Every image build (docker rung, `docker-smoke`) gets the deploy workflows' build args: `NUGET_PACKAGE_PAT` from `nuget-restore-token` plus the `docker-build-args` input, and the same token as the BuildKit secret `NUGET_PACKAGE_PAT` (both guarded by `test_scope.sh`), so a Dockerfile that needs them is not tolerated as a `docker` failure. |

**Never add a `yarn install` (or any install/execute) step to this gate** — it runs on plain `pull_request` against PR-controlled `package.json`/lockfile, and installing would execute freshly-published dependency code. It reads the lockfile statically and fetches only the renderer file it needs. See the README's React Native contract section for the full rationale.

---

## Workflow Templates

`workflow-templates/` holds the thirteen starter workflows GitHub surfaces in the "New workflow" picker for org repos. Each is a `<name>.yml` + `<name>.properties.json` pair (the `.properties.json` supplies `name`, `description`, `iconName`, `categories`). Each template's job `uses:` a reusable workflow at `@main`.

| Template | Calls reusable workflow | Trigger |
|---|---|---|
| `service-cicd` | `reusable-service-cicd.yml` | `push` on `main` + `workflow_dispatch` |
| `nuget-publish` | `reusable-nuget-publish.yml` | `push` on `main` + `workflow_dispatch` |
| `generic-chart-cicd` | `generic-chart-helm.yml` | `push` on `develop`, `main` + `workflow_dispatch` |
| `next-cloudflare` | `next-cloudflare-worker.yaml` | `push` on `develop`, `main` + `workflow_dispatch` |
| `vite-cloudflare` | `vite-cloudflare-worker.yml` | `push` on `develop`, `main` + `workflow_dispatch` |
| `android-app` | `android-build.yml` | `push` on `develop`, `main` + `workflow_dispatch` |
| `ios-app` | `ios-build.yml` | `push` on `develop`, `main` + `workflow_dispatch` |
| `flutter-android-app` | `flutter-android-build.yml` | `push` on `develop`, `main` + `workflow_dispatch` |
| `flutter-ios-app` | `flutter-ios-build.yml` | `push` on `develop`, `main` + `workflow_dispatch` |
| `critical-vuln-check` | `critical-vuln-gate.yml` | `pull_request_target` on `main`, `develop` |
| `dependabot-auto-merge` | `critical-vuln-gate.yml` (+ inline auto-merge job) | `pull_request_target` on `main`, `develop` |
| `react-native-contract-check` | `react-native-contract-gate.yml` | `pull_request` on `main`, `develop` |
| `verify` | `verify.yml` | `pull_request` on `main`, `develop`, `development`, `staging`, `gigstaging` + `workflow_dispatch` |

**When you add, rename, or change the interface of a reusable workflow that has a template, update the matching `workflow-templates/<x>.yml` AND its `.properties.json` in the same change.** The deploy/build templates (both Cloudflare, `generic-chart-cicd`, and the four mobile ones) trigger on `push` to `develop`/`main` plus `workflow_dispatch`, and gate a dev job and a prod job per branch with `if:` on `github.ref` / `github.ref_name`; `service-cicd` and `nuget-publish` trigger on `main` only. The two Security templates trigger on **`pull_request_target`** (never `push`): Dependabot's own PRs get no repository secrets and a read-only token under plain `pull_request`, so the gate could never read `DEPENDABOT_ALERTS_TOKEN`. That is safe only because they never check out or execute PR code. `react-native-contract-check` deliberately uses plain **`pull_request`**, because it must read the PR's own `package.json` and lockfile; it needs no secrets and must never install or run PR code.

**A template's `permissions:` must cover every scope that any job in its reusable workflow requests** — including the `critical-vuln-gate` job. The template's block is the ceiling the called workflow runs under, so a missing scope makes every repo created from it fail on its first run, before any job starts ("The nested job … is requesting 'contents: write', but is only allowed 'contents: read'"). Five templates shipped broken this way after #135 bulk-added `contents: write` to the reusable workflows without updating them. Any change to a reusable workflow's or a template's `permissions:` must leave `scripts/fleet/audit_template_permissions.py` (offline, run from the repo root) reporting 0 failures.

---

## Composite Action Reference

All 31 actions are composite. Call them in job steps with `uses: simplify9/.github/.github/actions/<name>@main`.

### Versioning & Tagging
- `determine-semver` — Computes the next `major.minor.patch` from git tags. Inputs: `major`, `minor`, `release-branch`, `current-ref`, `build-id`. Outputs: `version`, `git-tag`, `is-release`.
- `tag-github-origin` — Creates a lightweight git tag via the GitHub REST API (no checkout). Inputs: `github-token`, `repository`, `tag`, `sha`. Outputs: `created`, `ref`.

### Docker
- `docker-build-push` — Build + push (optionally multi-platform via Buildx/QEMU) up to three tags (version, branch name, `latest`). Inputs: `image-name`, `version`, `username`, `password`, `registry`, `platforms`, `build-args`, `build-secrets`, `push`. Outputs: `image-tags`, `image-digest`. **Build-only mode:** `push: 'false'` skips the registry login, so `username`/`password` are optional (used by the `verify` docker rung and `docker-smoke`).
  docker-build-push detects a shared in-cluster BuildKit from the runner's environment (S9_BUILDKIT_ENDPOINT, S9_BUILDKIT_TLS_DIR) and then uses buildx's remote driver, skips the type=gha cache and the build summary; multi-platform builds are refused there. GitHub-hosted behaviour is unchanged. Pass credentials as `build-secrets`, not `build-args`: build arguments are recorded with the build.

### Helm
> **Maintenance smell — three overlapping deploy actions.** `helm-deploy`, `helm-deploy-s9generic`, and `helm-generic` all wrap `helm upgrade --install` and re-implement the same concerns (kubeconfig decode, Helm/kubectl install, atomic rollback, `--set`/`--set-string` handling, release verification). They diverge in incidental details — input naming (`kebab-case` vs `snake_case`), chart source (OCI / ChartMuseum / Helm repo / local path), Helm version strategy, and whether a pre-deploy migration Job is supported. Every hardening fix has to be applied in three places. **Recommended direction:** consolidate into one parameterized deploy action covering every chart source with optional migration Job, standardizing on one input-naming convention and one secret path (`--set-string`); keep the old names as thin shims so existing callers aren't broken.

- `helm-generic` — `helm upgrade --install` of `s9genericchart` (default) from `https://charts.sf9.io`, with an optional pre-deploy DB migration Job (`init_job_image` + related `init_job_*` inputs). **Requires Helm 4**, always uses `--rollback-on-failure`. snake_case inputs (`app_name`, `namespace`, `kubeconfig_data`, `extra_set_values`, `secret_set_values`). Used by `generic-chart-helm.yml` and `generic-gateway-helm-template.yml`. Output: `chart-ref`.
- `helm-deploy` — Deploy from an OCI registry **or** ChartMuseum (`chart-source-type`). Detects Helm 3 vs 4. kebab-case inputs. Used by `reusable-service-cicd.yml` and `helm-deploy-values.yml`. `set-values` is split on commas; `set-values-lines` passes one `--set` per line and leaves commas to Helm (`helm-deploy-values.yml` uses it). The job summary records the chart version Helm resolved. Output: `chart-url`.
- `helm-deploy-s9generic` — Deploy from an OCI registry **or** a local chart directory (`chart-path` mode), with on-failure cluster diagnostics. Output: `chart-url`, `deployed-image`.
- `helm-package-push` — Package a chart and publish to OCI (`helm push`) or ChartMuseum (HTTP upload); optionally rewrites Chart.yaml version/appVersion and values.yaml image fields. Outputs: `chart-package`, `chart-url`.

### Gateway API (Cilium)
- `gateway-routing` — Pure rendering (no cluster access; logic in `render.sh`): produces the gateway/ingress/configmap Helm values file and the host/section lists. Outputs: `values-file`, `gateway-host-list`, `gateway-section-names-list`.
- `gateway-onboard` — Cluster-mutating (logic in `onboard.sh`): ensures the parent Gateway has the HTTP/HTTPS listeners and cert-manager Certificates for the requested hostnames before deploy. No outputs. Consumes the host/section lists from `gateway-routing`.

### .NET
- `dotnet-build` — Resolves a build target (existing `*.sln` or an ephemeral generated one), then `restore` -> `build` -> optional `test`. Output: `build-target`.
- `dotnet-pack-push` — `dotnet pack --no-build` -> `dotnet nuget push --skip-duplicate`; empty `projects` is a graceful skip. A push whose CLI output says `already exists at feed` counts as skipped, never as pushed. Outputs: `packages-pushed`, `packages-skipped`, `package-paths` (newly pushed only).
- **`dotnet-version` is a floor, not a selector** on GitHub-hosted runners: SDKs 8/9/10 are preinstalled in `/usr/share/dotnet` (where `setup-dotnet` also installs), so the newest SDK builds unless a `global.json` pins one. The org runners carry SDK 8 only, so there the newest of SDK 8 and the requested SDKs builds. Every .NET default is `10.0.x`.
- **NuGet jobs wait for `critical-vuln-gate`** (`needs: [version, critical-vuln-gate]`, run when it succeeded or was skipped) in every workflow that publishes packages — never let a package push race the gate.

**Project-list inputs** (`projects` / `test-projects` on `dotnet-build`, `projects` on `dotnet-pack-push`, and the `nuget-projects` workflow input) accept one or more glob patterns as a **space- OR newline-separated** list. A YAML `|` block scalar (one project per line) is honoured in full. These are split with `read -rd '' -a` — plain `read -ra` stops at the first newline and silently drops every entry after the first, so never revert to it.

### Cloudflare
- `generate-wrangler-config` — Generates `wrangler.toml` dynamically (plain Workers, OpenNext via `build-for-opennext`, static assets, SPA `not-found-handling`, route lists). Output: `config-path`.
- `setup-cloudflare-domain` — Adds a custom domain to a Cloudflare Pages project via the CF REST API (idempotent). Input `fail-on-error` (default `false`) makes failure non-blocking. Output: `domain-status`.

### iOS
- `ios-install-cert` — Imports a base64 `.p12` into a temporary keychain. Inputs: `p12Base64`, `p12Password`, `keychainPath`. Exports `KEYCHAIN_PATH` to `$GITHUB_ENV`.
- `ios-install-profile` — Installs a base64 `.mobileprovision` and extracts its UUID/Name. Input: `profileBase64`. Exports `IOS_PROFILE_UUID` / `IOS_PROFILE_NAME` to `$GITHUB_ENV`, plus best-effort `IOS_PROFILE_TEAM_ID` / `IOS_PROFILE_BUNDLE_ID` (empty, never fatal, if the profile omits them) so callers building an `ExportOptions.plist` don't re-decode the profile secret.
- `xcode-build` — `xcodebuild archive` (manual signing by default). Inputs: `workspace`, `scheme`, `configuration`, `archivePath`, `signingStyle`, `developmentTeam`, `provisioningProfileUuid`, `keychainPath`.
- `xcode-export` — `xcodebuild -exportArchive` -> `.ipa`. Inputs: `archivePath`, `exportOptionsPlist`, `exportPath`.

(There is no `xcode-setup` action — CocoaPods, Ruby/Bundler, and Xcode selection are handled inline by `ios-build.yml`.)

### React Native
- `check-react-native-contract` — Static (never installs or executes PR code) check that the lockfile-resolved `react` exactly matches the version `react-native`'s shipped renderer asserts, and that `react` isn't duplicated; reads the expected version from `node_modules` when present, otherwise fetches only the renderer file from the CDN. Falls back to Fabric's `reconcilerVersion` on RN ≥ 0.86 (Paper removed) and fails closed if it still can't determine the contract. Inputs: `working-directory`, `fail-on-unknown`. Outputs: `status`, `react`, `expected-react`. Used by `react-native-contract-gate.yml`.

### Verify
- `verify-plan` — Scope helper (`scope.sh`, tested by `test_scope.sh`, which also asserts the scope expression copied into `plan` and `result` stays identical). Inputs: `event-name`, `repository`, `pr-number`, `known-failing`, `deadline`, `stack`, `github-token`, `head-ref` (`github.head_ref || github.ref_name`). Outputs: `known_failing` (the caller's list before its deadline plus every `NEW_STEPS` id for this stack still within its own grace period: `effective_known_failing <list> <deadline> <today> [stack]`), `repo_known_failing` (the caller's list alone, for steps that only some runs tolerate, such as an explicitly opted-in `smoke`), `deadline` (the one this run applies: `effective_deadline` returns today on a `renovate/strict-*` branch, the developer-tool majors from `renovate/dev-tools.json` that merge by themselves; the contract job reads it, so those PRs also enforce the contract), `deps_changed`, `contract_mode`, `strapi_changed`. On a `renovate/*ios-toolchain*` branch `branch_known_failing` drops `ios` from both lists (react-native merges those by itself once the iOS build passes). A step id added after v1 goes in `NEW_STEPS` as `<stack>:<id>:<ship date + 56 days>` (`*` = every stack) so it starts tolerated with no caller change. Tolerance matches by step id, so scope an id by stack whenever it already blocks on another stack.
- `verify-contract` — Reports missing Verification Contract items (`contract.py`, stdlib only, tested by `test_contract.py`). Inputs: `stack` (required), `working-directory`, `deadline`. Outputs: `missing`, `mode` (`warn`/`enforce`). Each missing item is annotated at its own level (`levels` in the JSON): items added after v1 carry a ship date in `SINCE` and become errors at the later of the repo deadline and that date + `GRACE_DAYS` (56); the rest at the repo deadline; no valid deadline = warnings forever. `integration-tests` (.NET) reads `verify-dotnet-tests/classify.py` (imported by path). Adding an item means editing `contract.py` (and `SINCE` with its ship date), its test and the README table together.
- `verify-flutter-version` — `flutter_version.sh` (tested by `test_flutter_version.sh`, bash 3.2-safe) resolves the Flutter version for verify's `flutter`/`flutter-e2e` jobs and `flutter-android-build.yml`/`flutter-ios-build.yml`: input, else an exact `environment.flutter` in `pubspec.yaml` (the pin Renovate's pub manager bumps with the lock), else `3.x` plus a warning. A range or caret is not a pin (subosito rejects it). Inputs: `working-directory`, `flutter-version`. Output: `version`.
- `verify-node-version` — `node_version.sh` (tested by `test_node_version.sh`) resolves the Node version for web/strapi: input, else `.nvmrc`/`.node-version`, else the first `FROM node:<N>` in a Dockerfile (any case), else 24. Inputs: `working-directory`, `node-version`. Output: `version`.
- `verify-web-install` — `detect_pm.sh` picks npm/yarn/yarn-berry/pnpm from the lockfile (tested by `test_detect_pm.sh`), sets up Node, installs without modifying the lockfile. Inputs: `working-directory`, `node-version`. Outputs: `package-manager`, `runner`.
- `verify-node-deps` — `singletons.py` fails on duplicate `react`/`react-dom`/`react-native`/`next` in `node_modules` and, for npm, on invalid peers; reports "skipped (PnP)" instead of passing when there is no `node_modules`. Inputs: `package-manager` (required), `working-directory`, `names`.
- `verify-web-smoke` — `smoke.mjs` serves the build output and loads it in Chromium, failing on page or console errors (tested by `smoke.test.mjs` via `node --test`). Input: `working-directory`.
- `verify-dotnet-tests` — `classify.py` (stdlib, imports `../verify-secret-scan/scan.py`; tested by `test_classify.py`) sorts .NET projects: test project, Testcontainers (integration), Mvc.Testing, outside-system clients, refused (a config with a non-local connection string). `run_tests.sh` (tested by `test_run_tests_docker.sh` against the real SDK, `.sln` and `.slnx`) runs one kind from a `__verify_<kind>` solution copy via `dotnet sln remove`. Inputs: `kind`, `build-target` (empty = detect only), `working-directory`, `results-directory`. Outputs: `ran`, `has`. Also imported by `verify-contract` for the `integration-tests` item.
- `verify-web-e2e` — `e2e.sh` (helpers tested by `test_e2e.sh`) and `e2e_report.py` (tested by `test_e2e_report.py` against real Playwright 1.64 output in `testdata/`). Inputs: `working-directory`, `runner`. Output: `network`. Uses `../verify-netblock/netblock.sh` and `../verify-secret-scan/scan.py` by path. Everything that needs the internet (Chromium, `@mockoon/cli@9.9.0`) is installed before `netblock_on`. The browser install runs through `e2e_browser_install` (time limit `E2E_INSTALL_TIMEOUT`, default 600 s, then an `::error` naming the Playwright and Node versions, never a silent run until the job is cancelled), on the runner's Node 24 when `e2e_installer_hangs` (Playwright 1.x below 1.60 on Node 26+ stalls after the download), with a warning to update `@playwright/test`. Input `network-recheck` (verify.yml passes whether `network` is still tolerated): once false, a failure with blocked traffic fails without the unblocked re-run (`e2e_verdict` → `blocked`, `e2e_network_enforced`); the same input exists on `verify-maestro` and `verify-flutter-e2e`. Never re-run journeys against real hosts after the network deadline.
- `verify-flutter-e2e` — `flutter_e2e.sh` (helpers `flutter_e2e_defines`, `flutter_e2e_failed` tested by `test_flutter_e2e.sh`; helpers `flutter_e2e_verdict`, `flutter_e2e_result_line`, `flutter_e2e_summary` too, against a real one-file failure log in `testdata/`; reuses `e2e.sh`'s `e2e_scan_committed`/`e2e_after_retry`). Input: `working-directory`. Output: `network`. Warms Gradle with a debug build before the block and then stops its daemons (`flutter_e2e_stop_gradle`, memory), boots the emulator through `netblock_run`, runs `flutter test integration_test --no-pub` against the blocked emulator with the dart-defines (the host-side tool and its Gradle build stay outside the block, as in verify-maestro; each attempt capped at 10 minutes; a timed-out attempt, 124 or 137 per `flutter_e2e_timed_out`, is a plain fail with no re-run or re-check); a failure re-runs once blocked (flaky) before the network re-check (`flutter_e2e_verdict`), so a flake plus Android's own background traffic is never reported as a network need. Used by the `flutter-e2e` job (step id `e2e`, tolerated for flutter only via `NEW_STEPS`).
- `verify-maestro` — `maestro.sh` (helpers `maestro_flows`, `maestro_verdict` tested by `test_maestro.sh`). Inputs: `working-directory`, `apk`. Output: `network`. Boots the emulator through `netblock_run`, serves `e2e/mocks.json` (Mockoon) and starts Metro with `VERIFY_E2E`/`E2E_API_URL` (plus `EXPO_PUBLIC_` copies, `maestro_app_env`); Maestro itself runs outside the block (host-side driver); runs each `.maestro/` flow, re-runs failures once (flaky), lifts the block for one more re-run when traffic was blocked (`network=needed`). Evidence in `$RUNNER_TEMP/maestro-report`.
- `verify-result` — `evaluate.py` (stdlib, tested by `test_evaluate.py`): the `result` job's verdict. `TOLERATED_JOBS` maps an emulator job to its step id (`flutter-e2e`: `e2e`, `maestro`: `maestro`); such a job that failed or was cancelled without any `failed` output (its runner was lost before the collect step) is warned while the step id is in `KNOWN_FAILING`. Never widen it to jobs that report their own steps.
- `verify-emulator` — `emulator.sh`, a sourced library (no `action.yml`): `emulator_kvm`, `emulator_install` (API 34 `default` x86_64, AVD `verify`; before the block), `emulator_boot [PREFIX...]` (2 attempts x 300 s, stops waiting as soon as the emulator process exits, `-no-metrics`, Android's background traffic off after boot; exits 2 through `verify_infra_fail`), `verify_mem LABEL` (one `free -m` line in the step log), `emulator_stop` (waits until adb lists no emulator, SIGKILL after a grace period), `emulator_present` (adb still reaches the emulator; maestro and flutter-e2e call it before blaming the app for failed tests, and report a lost emulator as infrastructure), `emulator_guest_quiet` (after boot: `adb root`, then guest iptables reject system UIDs, so only apps installed later reach the runner's block; `emulator_system_uids` tested), `verify_infra_fail MESSAGE` (error + summary "(infrastructure, not the app)", exit 2), `emulator_boot_verdict` (tested by `test_emulator.sh` with a stub adb). Logs go to `EMULATOR_LOG_DIR` (callers point it at their evidence folder, so a step timeout still leaves them). We boot the emulator ourselves instead of `reactivecircus/android-emulator-runner` so it can run under `netblock_run`.
- `verify-mocks` — `mockoon.sh`, a sourced library (no `action.yml`): `mockoon_install` (pinned `@mockoon/cli`, before the block) and `mockoon_start FILE [PREFIX...]` (127.0.0.1:3901, proxy off, sets `MOCKOON_PID`, fails fast with the log). Tested by `test_mockoon.sh` against the real CLI.
- `verify-netblock` — `netblock.sh`, a sourced library (no `action.yml`): `netblock_hosts`, `netblock_on`, `netblock_run`, `netblock_off` (lift the block without restarting processes), `netblock_reset` (forget rejected traffic so far, e.g. an emulator's own boot chatter), `netblock_idle SECONDS` / `netblock_subtract` (mobile steps blame only destinations not seen while idle; `netblock_run` passes the caller's `PATH`, `HOME`, `USER` and `LOGNAME` through sudo), `netblock_count`, `netblock_blocked`. Blocks a process group, never the machine (the runner agent must keep talking to GitHub). Tested by `test_netblock.sh` (parser) and `test_netblock_docker.sh` (real iptables in Docker, as root and as a sudo user). Reused by the mobile e2e steps.
- `verify-secret-scan` — `scan.py` (stdlib, tested by `test_scan.py`; no `action.yml` yet, called by path) refuses committed CI data with personal data or secrets; exit 0/1/2; never prints a value (emails as `***@domain`, else first 4 characters). Holds `CI_ADMIN_EMAIL`/`CI_ADMIN_HASH` (public CI-only admin) and `STRAPI_SECRET_TABLES`. Do not weaken a pattern to get a fixture through: add the address to the repo's `ci/fixture-allow.txt` or regenerate the fixture.
- `strapi-rehearsal` — `rehearse.sh` boots Strapi on Postgres; with `strapi-changed: true`:
  - starts Postgres itself (caller `postgres-version`, else `fixture_pg_major` of the fixture, else 17)
  - scans `ci/fixture.sql.gz` (`verify-secret-scan --strapi-dump`), restores it, boots the base commit (git worktree) then HEAD
  - without a fixture, `seed.py` (stdlib, tested by `test_seed.py`) fills the booted base with generated entries (SQL CI admin + one `files` row, then the REST API with a full-access token); Strapi 5 only
  - a schema fixed in `config/database.*` is created by `prepare_schema` (the fixture is moved into it) and every query reads `REHEARSAL_SCHEMA`
  - requires `/_health` 204, `/admin` 200, and unchanged content-table row counts, columns (`compare_columns`), per-column value fingerprints (`column_fingerprints`/`compare_fingerprints`) and content-API responses
  - the API comparison is `api_check.py` (stdlib, tested by `test_api_check.py`): it logs in as the fixture's public CI admin, so fixtures must come from `scripts/strapi-fixture`
  - additions (new types, fields, meta) pass by design (`_covers`), like new columns; base and head each snapshot their own types
  - the rehearsal base is `rehearsal_base` (merge commit's first parent, else `base-sha`), used for the base boot and for `declared_changes`
  - `declared_changes` honours only the lines the PR adds to `ci/rehearsal-expected-changes.txt`, so never make it read the head file alone
  - uploads diffs as `strapi-rehearsal-diff` on failure
  - tested by `test_rehearse.sh`; its Postgres-backed test needs `PG_TEST_URL` Inputs: `base-sha`, `strapi-changed`, `working-directory`, `package-runner`.

### Shared
- `write-job-summary` — Appends a standardized, status-aware section to `$GITHUB_STEP_SUMMARY`. Inputs: `title`, `status` (`${{ job.status }}` -> SUCCESS / FAILED), `details`. Used by every reusable workflow.
- `check-critical-vulns` — Fails if the repository has any open critical-severity Dependabot alert. Uses `Link`-header cursor pagination against `GET /repos/{owner}/{repo}/dependabot/alerts?state=open&severity=critical` — this endpoint does **not** support page-number pagination (`page=N` is rejected with HTTP 400). Inputs: `dependabot-alerts-token` (required — a PAT/App token, **not** `GITHUB_TOKEN`, which cannot access this API regardless of granted permissions; see the `critical-vuln-gate.yml` note above), `repository` (defaults to the calling repo). Outputs: `critical-count`, `report-name`, `report-path`, `sla-overdue-count`. A second, independent `Evaluate vulnerability SLA (high/medium)` step flags open high alerts older than 30 days and medium older than 90 days (inputs `sla-mode` `warn`(default)|`enforce`, `high-max-age-days`, `medium-max-age-days`); `warn` only annotates (`[VULN-SLA]`) and writes a summary table, `enforce` fails on overdue alerts and on API/token errors (fail closed). Age filter `sla_overdue.jq` and exit decision `sla_decide.sh` are tested by `test_sla_overdue.sh`; it never alters the critical verdict. PR-branch verification (which lockfile an npm alert is checked against: a `package.json` alert uses only the lockfile beside it, and both lockfiles present means it stays blocking) is tested by `test_pr_branch.sh` with a fake `curl`. On a failure caused by real alerts it also uploads the still-blocking alerts as an unzipped `critical-vulns-<repo>-<run_id>.csv` run artifact (5-day retention) built by the sibling `alerts_to_csv.jq` — best-effort, it can never change the verdict. The upload step's `name:` must equal the file name: `overwrite` deletes by `name`, while `archive: false` names the artifact after the file. Fails closed on every error path (network failure, missing/rejected token, bad response, or a real critical alert). Reused at three call sites: the `critical-vuln-gate` reusable workflow (PR-time check + auto-merge gate) and the build-time gate embedded in every deploy/build reusable workflow.

---

## iOS-Specific Rules

- Always use **manual signing** in CI (`signingStyle: manual` in `xcode-build`). Automatic signing requires an interactive Xcode session.
- Certificate and profile installation must use `ios-install-cert` and `ios-install-profile` before the archive step.
- The build job runs on a macOS runner (`macos-runner`, default `macos-latest`); the **release job runs on `ubuntu-latest`** and uploads to TestFlight via `apple-actions/upload-testflight-build@v5` (App Store Connect API) — no macOS tooling needed for the upload.
- `xcode-version` accepts a major (`26`) or major.minor (`16.4`) selector (resolved by `maxim-lobanov/setup-xcode@v1`).
- Flutter iOS `marketing-prefix` accepts major.minor only (`X.Y`, default `1.0`). Its patch remains the `pubspec.yaml` patch plus `github.run_number`; the build number remains pubspec `+N` plus `github.run_number`.
- **CocoaPods caching:** two independent `actions/cache@v6` steps key on `Podfile.lock` — `~/.cocoapods/repos` (global spec repo, always restored) and `ios/Pods` (project Pods dir, skipped when `clean-reinstall-pods: true`).
- **ccache (`enable-ccache`, default `true`):** caches ObjC/C++ pod compilation under `~/Library/Caches/ccache`. No benefit for Swift targets. The workflow patches the Podfile to set `:ccache_enabled => true` when enabled.
- **Ruby/Bundler:** set `ruby-version` + `use-bundler: true` to manage CocoaPods via Bundler (`ruby/setup-ruby@v1` with `bundler-cache`).
- **Disk is logged, not reclaimed.** The Archive step prints free space before and after `xcodebuild`, and the failure report prints `df` plus an explicit low-disk error under 2 GB. There is deliberately **no** reclamation step here (unlike `android-build.yml`): macOS runners have ample headroom and this pipeline has never run short. The logging exists because a full filesystem truncates writes rather than refusing them, so it would surface as a corrupt archive, a bogus codesign result or a `PhaseScriptExecution` failure — never as "out of disk". Android lost two weeks to exactly that. If iOS ever does run short, the log will say so on the first run. Do not add a cleanup step here without evidence that one is needed.

## Android-Specific Rules

- `VERSION_CODE` = `github.run_number + version-code-offset`. Set `version-code-offset` high (default `80000`) when migrating from another CI system to avoid versionCode collisions on the Play Console. `VERSION_NAME` derives from `version-prefix` as a SemVer patch counter — `major.minor` fixed, `patch = base patch + run_number` (no carry/rollover, no upper bound) — unless `version-name-override` is set.
- Release uses `r0adkll/upload-google-play@v1` (a marketplace action) — **not** a Docker-based action. Track via `play-track` (default `internal`); set `changes-not-sent-for-review: true` for internal tracks.
- Gradle uses `gradle/actions/setup-gradle@v5` (Gradle home caching). Do **not** use `gradle/gradle-build-action` (archived). Do **not** add `cache: gradle` to `actions/setup-java` — it invokes `gradle-build-action` internally and conflicts with `setup-gradle`. Do not add a manual `actions/cache` step for `~/.gradle` — `setup-gradle` owns Gradle home caching.
- The workflow **itself** sets `org.gradle.caching=true` in the project's `gradle.properties` (the caller no longer needs to add it manually).
- **NDK defaults to `27.1.12297006` (r27b LTS)** for RN 0.85, overridable per caller via the `android-ndk-version` input, and installed via `sdkmanager`, not `actions/cache` — `/usr/local/lib/android/sdk/` is root-owned on GitHub-hosted runners, so `tar` extraction fails with `Cannot utime` / `Cannot change mode`. `sdkmanager` has the correct elevated permissions. The step **skips the install when `/usr/local/lib/android/sdk/ndk/<version>` already exists**: `sdkmanager` installs side-by-side, and the runner image already ships several NDKs (27.3/28.2/29.0 on ubuntu-24.04), so an unconditional install added ~2.8 GB of a second copy the build never resolved. Callers should set `android-ndk-version` to the `ndkVersion` in their own `android/build.gradle`; an empty string skips NDK setup entirely.
- **Runner disk exhaustion is the Android pipeline's signature failure — never debug the reported Gradle task first.** A release RN build does not fit next to everything `ubuntu-24.04` preinstalls. A full filesystem truncates the JVM's writes rather than refusing them, so Gradle fails in whichever task was writing at the time and the error names the wrong culprit: a cut-off merged baseline profile surfaces as `:app:compileReleaseArtProfile` -> `Class rules don't support flags, but 'HSP' were specified`; a cut-off AAB surfaces as `:app:signReleaseBundle` / `:app:packageReleaseBundle` -> `Location not within channel boundaries`; only sometimes does the honest `java.io.IOException: No space left on device` appear. It is timing-dependent, so **the same commit can fail and then pass on re-run** — that non-determinism is the tell. The `free-disk-space` input (default `true`) reclaims ~20 GB of unused toolchains before anything downloads; the build prints free space before and after Gradle, and the failure report emits an explicit out-of-disk error under 1 GB. Only set `free-disk-space: false` if a caller genuinely needs .NET/GHC/Swift/PowerShell/CodeQL in the same job.
- **`gradle-react-native-architectures` (default `arm64-v8a`) overwrites `reactNativeArchitectures` in the project's `gradle.properties`** — the workflow wins over whatever is checked in, so a caller's checked-in value is not what CI builds. `arm64-v8a` alone is the right default for current production devices and keeps the AAB small; a caller that genuinely needs more (say `armeabi-v7a` for old 32-bit installs) passes the list explicitly. Adding `x86`/`x86_64` is almost always wrong — they are emulator targets and mostly inflate the bundle. Decide it per app; do not infer the intent from a checked-in `abiFilters` list, which is frequently stale relative to what the app actually ships.
- **Node.js 24 opt-in:** both jobs set `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24: true` so `actions/cache`, `actions/setup-java@v6.0.1`, and `gradle/actions/setup-gradle@v5` use Node 24 ahead of GitHub's Node 20 retirement.
- `use-jetifier` (default `true`) runs `npx jetify` for AndroidX migration; disable for projects that don't need it.

---

## Flutter Mobile Rules

- **The Flutter workflows mirror their React Native counterparts on disk.** `flutter-android-build.yml` runs on the same `ubuntu-latest` as `android-build.yml`, so it carries the same `free-disk-space` input (default `true`) plus free-space logging around `flutter build appbundle` and in the failure report. `flutter-ios-build.yml` gets logging only, like `ios-build.yml`. The fleet rule is: **Ubuntu Android builds reclaim and log; macOS iOS builds log only.** Mirror any change to one onto its counterpart, or record the divergence here.
- Flutter Android is lighter than RN (no `node_modules`, no jetifier, no extra NDK install) and has no recorded disk failure — the reclamation there is parity insurance on a known-marginal runner, not a fix for an observed bug. Read the Android-Specific Rules entry on disk exhaustion for why the symptom never names the cause.
- Both Flutter callers are currently low-traffic (`S9hub-mono`, `yousefafandi-franovo-booking`); neither had run since 2026-08-18 as of 2026-09-03, so treat "it was green last time" as weak evidence about current runner conditions.

## Adding a New Composite Action

1. Create `.github/actions/<kebab-name>/action.yml`
2. Set `name:`, `description:`, `author: 'Simplify9'`
3. `runs.using: "composite"` — every `run:` step needs `shell: bash`
4. Declare all inputs with `description:` and either `default:` or `required: true`
5. If it installs a CLI tool (Helm, kubectl), use an input with a `latest` (or workflow-pinned) default so callers can override
6. Do not hardcode registry URLs or credentials — accept them as inputs
7. Follow the 4-pillar log framework with a namespaced `<PREFIX>_CP{N}_STATUS`

## Adding a New Reusable Workflow

1. Create `.github/workflows/<kebab-name>.yml`
2. Primary trigger: `on: workflow_call:` with full `inputs:` and `secrets:` blocks
3. Compute the version with `determine-semver` (`release-branch: github.event.repository.default_branch`) rather than `if:`-gating on `github.ref`
4. Bind deploy/release jobs to a GitHub Environment input and gate optional deploys with a boolean (`deploy:`) or an empty-environment check
5. Upload artifacts with `retention-days: 1` unless the artifact has a cross-pipeline use case
6. Call `write-job-summary` (with `status: ${{ job.status }}`) at the end of each job
7. If the workflow should be offered as a starter, add a paired `workflow-templates/<name>.yml` + `.properties.json`, whose `permissions:` grants every scope the workflow's jobs request (verify with `scripts/fleet/audit_template_permissions.py`)

---

## What NOT To Do

- **Do not hardcode runs-on: ubuntu-latest (or any hosted label)** in a Linux job — use the vars expression above; the hosted label lives in the organisation variable S9_HOSTED_RUNNER.
- **Do not hardcode CLI versions** (Helm, kubectl, Node) inside action `run:` scripts — use action inputs with defaults so callers can override
- **Do not add `on: push:` or `on: pull_request:` triggers** to files in `.github/workflows/` — all triggers come from caller repos (templates in `workflow-templates/` are the place for `push`/`workflow_dispatch`)
- **Do not use `gradle/gradle-build-action`** — it is archived; use `gradle/actions/setup-gradle@v5`
- **Do not add `cache: gradle` to `actions/setup-java`** — it invokes `gradle-build-action` internally and silently disables the `setup-gradle` cache restore
- **Do not add a manual `actions/cache` step for `~/.gradle`** — `setup-gradle` already owns Gradle home caching
- **Do not use `actions/cache` for `/usr/local/lib/android/sdk/` paths** — root-owned on GitHub-hosted runners; use `sdkmanager` to install NDK/CMake directly
- **Do not pass secrets as regular inputs** — declare them under `on.workflow_call.secrets:`
- **Do not mix Helm config and secret values** in a single `--set` call — use `--set-string` (`helm-set-secret-values` / `secret_set_values` / `secret-set-string-values`) for anything sensitive or containing special characters
- **Do not call composite actions via local `./.github/actions/...` paths from inside the reusable workflows** — use the external `simplify9/.github/.github/actions/<name>@main` form so runs use the published actions
- **Do not reintroduce a Docker-based mobile upload action** — TestFlight and Play uploads use the pinned marketplace actions

---

## Keeping Documentation Up to Date

**After every change to this repository, update `README.md` (caller-facing) and this `AGENTS.md` (conventions) to reflect the current state.** `CLAUDE.md` points at this file as the authoritative contract, so keep it accurate.

Specifically, update the docs whenever you:

- Add, remove, or rename a workflow, composite action, or workflow-template
- Add, change, or remove an input or secret on any workflow or action
- Change a pinned action version or a CLI tool version default
- Change the default value of any documented input
- Change deployment infrastructure (registry, cluster, chart repo URL, chart name)

An outdated README is a source of broken pipelines and wasted debugging time — treat it as part of the same change, not an afterthought.
