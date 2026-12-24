# DocketHall Release & Branching Process

DocketHall uses **release branches (`release/<major>.<minor>`)** alongside a moving **`main`** branch.

## Branches & Tags
- **`main`** *(protected)* — Active integration branch for the next release (`1.1+`). New features and bug fixes enter `main` via Pull Request only.
- **`feat/*`, `fix/*`, `docs/*`** — Short-lived working branches created from `main` and merged back via PR once CI passes.
- **`release/<major>.<minor>`** *(protected, e.g., `release/1.0`)* — Long-lived maintenance branch for a shipped minor release. Receives **bug fixes and security patches only** (no new features).
- **`v<major>.<minor>.<patch>`** *(signed, annotated Git tags, e.g., `v1.0.0`, `v1.0.1`)* — Immutable release points on `release/*` branches. Sign them (`git tag -s`) with the release key (see [Release signing key](#release-signing-key)): the release workflow publishes nothing for an unsigned `v*` tag, and self-hosted servers do not install it.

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

## How old a version can be upgraded

A city can upgrade directly to a new release from any release of the **two years** before it. The same limit applies to restoring a backup. The two years count from the first release that a real city runs; nothing older is supported.

- **Older than that:** upgrade first to a release that still accepts the old version, then to the new one. Restore an old backup the same way: into a release that accepts it, then upgrade. Keep every signed `v*` tag and its images, because a city may need one for this.
- **Refused, not damaged:** a release that is too new for a database or a backup says so and changes nothing.
- **Removing old migrations:** only in a major release, at most once a year, and only migrations that every release of the last two years already has. Fold them into the starting schema, and name the oldest version that can upgrade directly in the release notes.
- **Backups are not an archive.** Records a city must keep for longer than two years should also be exported in a format that does not need DocketHall.

The parts that enforce this are still to be built: see "Before the first city, and after" in the [engineering checklist](ENGINEERING_CHECKLIST.md).

---

## Release signing key

| | |
| --- | --- |
| Public key | `scripts/release-signing-key.asc` |
| Fingerprint | `F920545F4D322CD95D01A0E766BE10D892319828` |

Servers accept a commit or tag only when `git verify-commit --raw` / `git verify-tag --raw` reports a valid signature by exactly this key. Commits merged on GitHub are signed by GitHub, not by this key, so **a merge into `main` does not reach servers until a signed `vX.Y.Z` tag that contains it is pushed**:

```bash
git checkout main && git pull
git tag -s v1.1.0 -m "DocketHall 1.1.0"
git verify-tag --raw v1.1.0 2>&1 | grep 'VALIDSIG.*F920545F4D322CD95D01A0E766BE10D892319828$'
git push origin v1.1.0
```

A server only moves forward: it installs a tag only if the tag contains the version it is running. A tag made on a `release/*` branch is therefore skipped by servers already running a later commit of `main`, and after a server has installed `v1.1.1` from `release/1.1`, the next tag it can install must contain `v1.1.1` (merge the release branch back into `main` before tagging there).

Any commit signed with this key counts as approved if it becomes the tip of `main`. Do not push such a commit to `main` unless servers should install it.

### Servers that still trust GitHub's key

Versions before this change shipped GitHub's web-merge key (`968479A1AFF927E37D1A566BB5690EEEBB952194`) as the release key. Such a server moves over in two upgrades:

1. Its old updater accepts the tip of `main` only while GitHub signed that commit, so land the change with **Create a merge commit** or **Squash and merge** on GitHub (not *Rebase and merge*, and not a local push), wait for the release workflow to publish the images, and upgrade the server.
2. The next upgrade runs the new updater. Before checking anything it imports the release key from the version already installed and removes GitHub's key from `/etc/civicdesk/gnupg`. From then on only signed releases are installed.

A server that missed step 1 can be moved by hand, after comparing the fingerprint with the one above:

```bash
cd /opt/civicdesk && sudo git fetch origin main
sudo git show origin/main:scripts/release-signing-key.asc | gpg --show-keys --with-fingerprint
sudo git show origin/main:scripts/release-signing-key.asc | sudo GNUPGHOME=/etc/civicdesk/gnupg gpg --import
```

### Replacing the key

Change the key file, `RELEASE_KEY_FINGERPRINT` in `scripts/release-tag.sh` and the copies in `scripts/install-vps.sh`, and publish that version **signed with the old key**. Sign later releases with the new key. Servers that skip the changeover version install it first and the later release on their next upgrade.

---

## Python dependencies

`api/requirements.in` and `api/requirements-dev.in` hold the allowed ranges. The image and CI install the exact, hash-checked versions in `api/requirements.txt` and `api/requirements-dev.txt`. After editing a `.in` file, regenerate both locks (needs Docker) and commit them:

```bash
./scripts/lock-requirements.sh                            # keep locked versions where possible
./scripts/lock-requirements.sh --upgrade-package fastapi  # move one package
./scripts/lock-requirements.sh --upgrade                  # move everything
```

Dependabot updates the ranges and locks together.

---

## GitHub Branch Protection (Recommended Settings)
In **GitHub → Settings → Rules → Rulesets**, create a ruleset targeting `main` and `release/*`:
- **Require a pull request before merging** (enforce for admins/bypass list empty so direct pushes are blocked).
- **Require status checks to pass** (`playwright-e2e` and backend/frontend CI).
- Add a second ruleset for tags matching `v*` that restricts who can create, move and delete them.
- **Restrict deletions** and **Block force pushes**.

---

## Hosting & `dockethall-provisioner` Tags
- **Stable production cities:** Pin to a release tag (e.g., `dh provision <slug> --tag v1.0.0`).
- **Demo / beta cities:** Track `latest` (built from `main`).
