# Contributing to DocketHall

Start with [the architecture guide](docs/ARCHITECTURE.md): it shows how the parts fit and where new code goes.

## Set up

You need Docker, Python 3.15 and Node 26, the versions CI uses.

```bash
python3.15 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r api/requirements-dev.txt
(cd web && npm ci)
./scripts/deploy.sh        # builds and starts the site at http://localhost:8080
```

Run `./scripts/deploy.sh` again to redeploy; it keeps your data.

## Sending a change

1. Work on a branch.
2. Commit, push and open a pull request. The hooks described below run the quick checks first.
3. Let CI run the lint, type checks, tests and build, then fix what fails. A branch with no pull request is not tested.

One check, `planted-bugs-in-changes`, makes small mistakes in the lines of `api/app` that you changed and fails if no test notices one in the code for money, sign-in or who sees what, or a query anywhere that loses its `id = %s`. Elsewhere it only warns. Add a test that does, or, where the mistake would make no difference to anyone, mark the line `# harmless: <reason>`. [`tests/README.md`](tests/README.md#planted-bugs) says more.

Run `./scripts/install-hooks.sh` once to turn on two hooks, in this folder and in all its git worktrees:

- **Before a commit:** the security guard, Ruff, `mypy`, and the web app's lint and type check.
- **Before a push that changes `api/`, `web/` or `tests/`:** a few quick files of `tests/rules`, about half a minute. They run on the commits being pushed, not on your working files. If one fails, nothing is pushed.

Both use `.venv`, or Docker where the computer's Python is too old. With neither, they say that CI will run the checks, and go on. Every other test runs in CI, on every pull request.

## Size and review

Keep a pull request under 1,000 changed lines, not counting files that a program writes. Over that, CI warns but does not fail.

- Move or rename code in one pull request, and change what it does in another.
- Split a large refactor by package.

Some changes need an independent review before they are merged:

- `api/app/auth`, `api/app/sign_in`, `api/app/payments`, `api/app/tenancy` and `api/app/storage`
- uploading files, and who may open them
- anything new that lets somebody in, such as another kind of token

Independent means another person, or a new AI session that did not write the change and is given only the diff, for example with `/code-review` or `/security-review`. Say in the pull request who or what reviewed it, and what was found.

When a review finds a fault, look for the same fault elsewhere, and add a test or a rule in `tests/rules` that catches every case of it, not only the one found.

GitHub does not require an approval. While there is one maintainer, it cannot: nobody can approve their own pull request, and no one may bypass the [rulesets](docs/RELEASE_PROCESS.md#github-rulesets), so nothing could be merged. Require one once there is a second maintainer.

## Running checks

```bash
./scripts/test-docker.sh tests/features/permits/test_fees.py  # only the backend tests you name
cd web && npx vitest run src/core/__tests__/money.test.js     # only the frontend tests you name
```

Everything, for debugging a CI failure or when you are asked to:

```bash
./scripts/test-docker.sh          # every backend test, against a real PostgreSQL container
pytest -m "not db"                # backend tests that need no database
ruff check api/app tests/ scripts/ e2e/a11y/tools/ && mypy && python3 scripts/security_guard.py
cd web && npm run lint && npm run typecheck && npm test && npm run build
```

Browser tests are in `e2e/`. Specs numbered 20 to 29 each finish a staff task; they run side by side, so a test there makes its own records and leaves shared switches alone. Read [`tests/README.md`](tests/README.md) or [`web/src/test/README.md`](web/src/test/README.md) before adding a test. Every bug fix comes with a test that fails without the fix.

## Naming and code rules

- The web app is written in TypeScript: see [docs/TYPESCRIPT.md](docs/TYPESCRIPT.md). Write web files as `.ts` or `.tsx`; only tests may be JavaScript.

- Name files for their subject, not `helpers`, `utils`, `mod` or `X_and_Y`. Name a test for the behavior, never for a review or ticket.
- No star imports, and no imports of another feature's private (`_name`) functions.
- Money is whole cents. Dates use the city's time zone (`values/civic_time.py`).
- Read database rows by name. Change the schema only through a migration, never in a feature's `TABLES`.
- Never hide an error: handle it, log it, or show it.
- Search for an existing helper before writing one.
- Never add to the lists of lint, type or coverage exceptions.
- A change to a screen updates its guide in `api/app/help_docs/`, or in `help_docs/` of its module. Bold is only for on-screen names.
- Python dependencies: edit `api/requirements*.in`, then run `./scripts/lock-requirements.sh`.

Existing code does not meet all of these yet; the [engineering checklist](docs/ENGINEERING_CHECKLIST.md) tracks that.
