# DocketHall Release & Branching Process

DocketHall uses **release branches (`release/<major>.<minor>`)** alongside a moving **`main`** branch.

## Branches & Tags
- **`main`** *(protected by the [rulesets](#github-rulesets) below)* — Active integration branch for the next release (`1.1+`). New features and bug fixes enter `main` via Pull Request only.
- **`feat/*`, `fix/*`, `docs/*`** — Short-lived working branches created from `main` and merged back via PR once CI passes.
- **`release/<major>.<minor>`** *(protected by the same rulesets, e.g., `release/1.0`)* — Long-lived maintenance branch for a shipped minor release. Receives **bug fixes and security patches only** (no new features).
- **`pilot/0.<minor>`** *(not protected, e.g., `pilot/0.9`)* — What the pilot city runs. Fixes are pushed to it directly. See [Running the pilot](#4-running-the-pilot-eg-091).
- **`v<major>.<minor>.<patch>`** *(signed, annotated Git tags, e.g., `v1.0.0`, `v1.0.1`)* — Immutable release points on `release/*` and `pilot/*` branches. Sign them (`git tag -s`) with the release key (see [Release signing key](#release-signing-key)): the release workflow publishes nothing for an unsigned `v*` tag, and self-hosted servers do not install it.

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
   List the release first, as in [Making a release](#making-a-release).

### 3. Cutting the Next Minor Release (e.g., `1.1.0`)
1. When `main` is ready to freeze for `1.1`, list the release as in [Making a release](#making-a-release), then:
   ```bash
   git checkout main && git pull
   git branch release/1.1
   git tag -s v1.1.0 -m "DocketHall 1.1.0"
   git push origin release/1.1 v1.1.0
   ```
2. `main` immediately continues toward `1.2`.

### 4. Running the Pilot (e.g., `0.9.1`)
The pilot city keeps its records when it moves to `1.0.0`. Its branch has no ruleset, so that a fix can go out quickly. The signed tag decides what its server installs.

1. Start the branch from `main` once: list `v0.9.0` as in [Making a release](#making-a-release), then create `pilot/0.9` and the signed tag `v0.9.0` on that commit.
2. Push a fix to `pilot/0.9`. When its CI run has passed, tag it. `v0.*` releases need no entry in `scripts/supported-releases.json` while they have exactly the migrations of a listed release.
   ```bash
   git checkout pilot/0.9 && git pull
   git tag -s v0.9.1 -m "DocketHall 0.9.1"
   git push origin v0.9.1
   ```
3. Bring each fix to `main` too, through a pull request.
4. **A change to the tables goes into `main` first.** Cherry-pick its migration from there, with its number, after every earlier migration on `main`. Two different migrations with one number would leave the city without one of them. Then list the release: steps 1 and 2 of [Making a release](#making-a-release), pushed to the pilot branch and brought to `main`.
5. Before tagging `v1.0.0`, merge `pilot/0.9` into `main` with a merge commit. The city's server installs only a tag that contains the version it runs.

---

## How old a version can be upgraded

A city can upgrade directly to a new release from any release of the **two years** before it. The same limit applies to restoring a backup. The two years count from the first release that a real city runs; nothing older is supported. The migrations from before that release are folded with no last release (`None`), so a database or backup that lacks one is refused.

- **Older than that:** upgrade first to a release that still accepts the old version, then to the new one. The server's updater does this by itself: it installs the newest signed release that accepts the installed one, waits until every stack runs it, and goes on from there. The refusal names the release for those who upgrade by hand. Restore an old backup the same way: into a release that accepts it, then upgrade. Keep every signed `v*` tag and its images, because a city may need one for this.
- **Refused, not damaged:** a release that is too new for a database or a backup says so and changes nothing.
- **Removing old migrations:** only in a major release, at most once a year, and only migrations that every release of the last two years already has. See [Folding old migrations](#folding-old-migrations).
- **Backups are not an archive.** Records a city must keep for longer than two years should also be exported in a format that does not need DocketHall.

`scripts/supported-releases.json` lists the releases with their dates and migrations, and `oldest_direct`, the oldest that can upgrade directly (`null`: no limit). It is empty until the first release that a real city runs. CI checks on every run that no released migration was changed or lost (`tests/rules/test_supported_releases.py`), and that the database and backup saved with each listed release can still be upgraded and restored (`tests/platform/test_release_upgrades.py`).

### Making a release

The release workflow publishes nothing for a `v*` tag that is not listed (except [pilot releases](#4-running-the-pilot-eg-091) with the same tables), or whose commit has no passing CI run other
than a pull request's (a pull request that changes no page skips the WCAG check). It also repeats `pip-audit` and `npm audit`, since a hole in
a dependency may have become known after that run. A newer push cancels a branch's run; if the commit to be
tagged has none, run `gh workflow run ci.yml --ref <branch or tag>` while it is the tip. Before tagging:

1. Download the `saved-release` artifact from the CI run of the commit to be released: `gh run download <run-id> -n saved-release -D /tmp/saved-release`. It holds a small city with made-up records.
2. Run `python3 scripts/supported_releases.py add v1.1.0 --saved /tmp/saved-release`. Add `--date` if it will not be released today.
3. Commit `scripts/supported-releases.json` and `tests/releases/v1.1.0/` through a pull request. If a migration is merged in the meantime, start again from step 1.
4. Test accessibility: run `e2e/a11y/tools/wcag-run.sh all` on the commit to be released, commit the results through a pull request, and check that `e2e/a11y/tools/wcag-run.sh all --check` says every WCAG criterion passed. It takes seconds and ends with an error if anything fails or is out of date. If a change under `api/` or `web/` is merged in the meantime, run both again. [How it works and how long it takes](../e2e/a11y/RUNNING.md).
5. [Rehearse the deployment](DEPLOYMENT_REHEARSAL.md) of that commit: first with the workflow, then on two throwaway servers. Record the date, the commit, the result and any issues opened, as the guide says. Do not tag while a step fails.
6. Once CI has passed on the merged commit's branch, tag it.

Bring the entry and files of a patch release made on a `release/*` branch to `main` as well. Never remove an entry younger than two years.

### Folding old migrations

Folding moves the changes of old migrations into the starting tables, in one pull request:

1. Choose migrations that every release of the last two years has, from the first on without gaps, in the shared list or a module's.
2. Write what they did into `TABLES`, and into `add_defaults` if they changed first rows. Change the hash in `tests/rules/schema_baseline.txt`; no other change may touch it.
3. Delete them, and add `Folded(("0001", "0002"), "v2.9.0")` to `FOLDED` in `migrations.py`, or to `folded` of the module, with the last release that still has them as migrations. Later migrations keep their numbers.
4. Set `oldest_direct` to the oldest release that has them all. It must be the first of its branch, such as `v2.1.0`, because a server on a later release does not contain a patch such as `v2.1.3`. Delete the folders in `tests/releases/` of older releases, but keep their entries.
5. Name that version in the release notes.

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

Once a day the *Signed release check* workflow compares `main` with the newest tag signed with this key. When there is no such tag, or `main` is more than 14 days or 500 commits ahead of it, the workflow opens an issue, and closes it after a signed release. The limits are in `scripts/release-lag.sh`.

Any commit signed with this key counts as approved if it becomes the tip of `main`. Do not push such a commit to `main` unless servers should install it.

### Servers that still trust GitHub's key

Versions before this change shipped GitHub's web-merge key (`968479A1AFF927E37D1A566BB5690EEEBB952194`) as the release key. Such a server moves over in two upgrades:

1. Its old updater accepts the tip of `main` only while GitHub signed that commit, so land the change with **Create a merge commit** or **Squash and merge** on GitHub (not *Rebase and merge*, and not a local push), wait for the release workflow to publish the images, and upgrade the server.
2. The next upgrade runs the new updater. Before checking anything it imports the release key from the version already installed and removes GitHub's key from `/etc/dockethall/gnupg`. From then on only signed releases are installed.

A server that missed step 1 can be moved by hand, after comparing the fingerprint with the one above:

```bash
cd /opt/dockethall && sudo git fetch origin main
sudo git show origin/main:scripts/release-signing-key.asc | gpg --show-keys --with-fingerprint
sudo git show origin/main:scripts/release-signing-key.asc | sudo GNUPGHOME=/etc/dockethall/gnupg gpg --import
```

### Replacing the key

Change the key file, `RELEASE_KEY_FINGERPRINT` in `scripts/release-tag.sh` and the copies in `scripts/install-vps.sh`, and publish that version **signed with the old key**. Push its tag before the change is merged into `main`, because the release workflow checks a tag against the key on `main`. Sign later releases with the new key. Servers that skip the changeover version install it first and the later release on their next upgrade.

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

## GitHub rulesets

GitHub enforces the rules on this page only while these rulesets exist and their **Enforcement status** is **Active**. A ruleset set to *Disabled* does nothing. Check them in **GitHub → Settings → Rules → Rulesets** before each release.

| Ruleset | Target | Rules | Bypass list |
| --- | --- | --- | --- |
| Protect main and release branches | Branches: default branch, `release/*` | Restrict deletions; Block force pushes; Require a pull request before merging; Require status checks to pass: `backend-and-static-tests`, `frontend-tests-and-build`, `playwright-e2e`, `planted-bugs-in-changes`, `wcag-on-changes`, with branches up to date | Empty |
| Release tags: who may create | Tags: `v*` | Restrict creations | Only the people who hold the release key |
| Release tags: never change | Tags: `v*` | Restrict updates; Restrict deletions; Block force pushes | Empty |

The two tag rulesets are separate so that the people who may create a release tag still cannot move or delete one.

The release workflow checks a tag against the key and the script on `main`, not those in the tagged commit. GitHub still runs the workflow file of the tagged commit itself, so the tag rulesets are what decides who can publish a release. Do not make *Signed release check* a required status check: it does not run on pull requests.

---

## Hosting & `dockethall-provisioner` tags

A name such as `latest` or `v1.1.0` in the container registry can be pointed at another image later. `sha-<commit>` names one version, and servers check that its signature was made for that commit.

- **Production cities:** use the commit of a signed release: `dh provision <slug> --tag "sha-$(git rev-parse 'v1.1.0^{commit}')"`, after `git verify-tag` as [above](#release-signing-key).
- **If you do deploy a `vX.Y.Z` image**, run `git fetch --tags` in the checkout first. `scripts/deploy.sh` then also checks that the image was built from the commit of that tag; without the tag it checks only that the image was signed for that tag name.
- **`latest`** follows every merge into `main`. Use it only for a demo that holds no city's records.
