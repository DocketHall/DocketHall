# DocketHall Release & Branching Process

DocketHall uses **release branches (`release/<major>.<minor>`)** alongside a moving **`main`** branch.

## Branches & Tags
- **`main`** *(protected)* — Active integration branch for the next release (`1.1+`). New features and bug fixes enter `main` via Pull Request only.
- **`feat/*`, `fix/*`, `docs/*`** — Short-lived working branches created from `main` and merged back via PR once CI passes.
- **`release/<major>.<minor>`** *(protected, e.g., `release/1.0`)* — Long-lived maintenance branch for a shipped minor release. Receives **bug fixes and security patches only** (no new features).
- **`v<major>.<minor>.<patch>`** *(signed, annotated Git tags, e.g., `v1.0.0`, `v1.0.1`)* — Immutable release points on `release/*` branches. Sign them (`git tag -s`) with the key published in `scripts/release-signing-key.asc`: self-hosted servers upgrade to a release tag only if its signature verifies.

---

## Standard Workflows

### 1. Shipping a New Feature
1. Branch from `main`:
   ```bash
   git checkout main && git pull
   git checkout -b feat/<short-name>
   ```
2. Develop, run local tests (`npm test`, `./scripts/test-docker.sh`), and push the branch.
3. Open a Pull Request into `main`. Merge only after CI checks pass.

### 2. Patching a Shipped Release (e.g., `1.0.1`)
1. Fix the bug via a normal PR into `main` first (so `main` never regresses).
2. Cherry-pick the fix commit onto a short-lived branch from `release/1.0`:
   ```bash
   git checkout release/1.0 && git pull
   git checkout -b fix/1.0-<short-name>
   git cherry-pick -x <commit-sha>
   git push -u origin fix/1.0-<short-name>
   ```
3. Open a PR into `release/1.0`. After it merges and CI passes, tag the patch release:
   ```bash
   git checkout release/1.0 && git pull
   git tag -s v1.0.1 -m "DocketHall 1.0.1"
   git push origin v1.0.1
   ```

### 3. Cutting the Next Minor Release (e.g., `1.1.0`)
1. When `main` is ready to freeze for `1.1`:
   ```bash
   git checkout main && git pull
   git branch release/1.1
   git tag -s v1.1.0 -m "DocketHall 1.1.0"
   git push origin release/1.1 v1.1.0
   ```
2. `main` immediately continues toward `1.2`.

---

## GitHub Branch Protection (Recommended Settings)
In **GitHub → Settings → Rules → Rulesets**, create a ruleset targeting `main` and `release/*`:
- **Require a pull request before merging** (enforce for admins/bypass list empty so direct pushes are blocked).
- **Require status checks to pass** (`playwright-e2e` and backend/frontend CI).
- **Restrict deletions** and **Block force pushes**.

---

## Hosting & `dockethall-provisioner` Tags
- **Stable production cities:** Pin to a release tag (e.g., `dh provision <slug> --tag v1.0.0`).
- **Demo / beta cities:** Track `latest` (built from `main`).
