# WCAG checks

These test each WCAG 2.2 Level A and AA criterion in a real browser. The report says which ones are tested so far.

**To run everything, or to see whether a commit may be released, use `e2e/a11y/tools/wcag-run.sh`.** [`RUNNING.md`](RUNNING.md) explains
it. The rest of this page says what each part does.

| File | What it holds |
|---|---|
| `states.js` | Every page and dialog the checks open. A test fails when a menu leads to a page that is not listed. |
| `checks.js` | The checks. Each problem names its criterion. |
| `content.js` | Checks of what a page says and how it looks: contrast, reading order, labels, languages. |
| `actions.js` | Checks that press, point and type. Nothing they do reaches the server. |
| `sample.sql`, `samples.js` | Made-up records for those pages, such as a resident's bills and an agenda at each stage. |
| `tasks.js` | Whole tasks, such as signing in. |
| `formTasks.js` | Whole tasks with forms in several steps: reserving a spot and publishing an agenda. |
| `judge.js` | Gathers what only a reader can judge, such as whether a link says where it goes. |
| `answers.json` | The AI judge's answers. A test run looks them up and asks nobody. |
| `judging.js` | Puts new words before an AI judge with `web_judge_prompt.md`, and keeps the answers that count. `judges.json` says who judged. |
| `exam.js` | Examples with known answers, mixed in with what the judge reads. |
| `faults.js` | Small pages with one planted fault each. Every criterion a check covers needs at least one. |
| `matterhorn/` | The conditions of the Matterhorn Protocol for the PDFs, and their results. See [`PDF_TESTING.md`](PDF_TESTING.md#the-matterhorn-protocol). |
| `criteria.json` | The 55 criteria, and the ways each one `needs` to be tested: `page`, `judge` or `screen reader`. |

```bash
cd e2e && npx playwright test --project wcag --workers 4
python3 ../e2e/a11y/tools/generate_a11y_evidence.py --out ../artifacts/a11y    # writes WCAG_RESULTS.md; needs Python 3.11
```

Add `--publish` before a release, after a full run and a full VoiceOver run. It saves the results that ship with DocketHall
and appear on a city's accessibility statement, and it writes the tables in `docs/ACCESSIBILITY_STATEMENT.md`. A criterion
that did not pass needs a `failure` in `criteria.json`: what that means for a person using the site, and any way around it.

Words that nobody has judged yet do not fail a test. The report then says "Partly tested" and the `judge-*.json` files in
the results list them under `items`. `e2e/a11y/tools/wcag-run.sh web` puts them before a new AI judge, together with the examples in
`exam.js`, and adds its answers to `answers.json`. Use the sample data only (`POST /api/backup/seed-demo` on an empty
database, then `sample.sql`), so that no city's data gets into this repository.

CI runs these on each pull request that changes `api/`, `web/`, `e2e/` or how CI starts the site, as the check
`wcag-on-changes`, and after each merge into `main` or a `release/*` branch. When they fail on a pull request, the artifact
`wcag-failure` names the pages and criteria. A failure on `main` opens an issue.

A criterion passes only when every page is clean and every fault planted for it was caught. With no evidence it is "Not tested".

### Features that are off in a new city

The checks open only what a new city has turned on. When one of these is turned on by default, add its pages to `states.js`
and its messages to a VoiceOver spec: Newsletters & Groups, and Personal Access Tokens (MCP).

## PDFs

`pdf_criteria.json` says how each criterion is tested for the PDFs DocketHall makes, or why it does not apply. They are
tested by scripts, by an AI judge that reads their pages and tags, and by the same judge reading what VoiceOver said.
[`PDF_TESTING.md`](PDF_TESTING.md) has every step and command.

## VoiceOver

Three criteria also need a screen reader: 2.4.1 (skip link), 4.1.2 (names, roles and states) and 4.1.3 (status messages).
The tests in `e2e/voiceover` press the keys in Safari's engine and listen to what VoiceOver says.

VoiceOver cannot run in CI. Run the tests on an Apple silicon Mac, in a virtual machine, against a throwaway copy of DocketHall:

```bash
VOICEOVER_APP_PORT=8123 e2e/voiceover/run-in-vm.sh             # every test; saves e2e/voiceover/results.json
VOICEOVER_APP_PORT=8123 e2e/voiceover/run-in-vm.sh specs/11    # some of them; does not change that file
```

The top of the script says how to set it up. Never turn VoiceOver on for this on your own Mac.

### A full run, from the start

Commit your changes first. Then, from the repository's top folder, make a throwaway copy of DocketHall with a new, empty
database. Never use a city's copy: the tests save records and change settings. These settings are unsafe for a real
site, so the copy listens on `127.0.0.1` only.

```bash
docker build -t vo-api ./api && docker build --no-cache -t vo-web ./web   # a reused build looks older than your commit
docker network create vo-net
docker run -d --name vo-db --network vo-net --network-alias db \
  -e POSTGRES_DB=dockethall -e POSTGRES_USER=dockethall -e POSTGRES_PASSWORD=testpassword postgres:16-alpine
until docker exec vo-db pg_isready -h 127.0.0.1 -U dockethall; do sleep 1; done
docker run -d --name vo-api --network vo-net --network-alias api -e APP_BASE_URL=http://localhost:8123 \
  -e POSTGRES_HOST=db -e POSTGRES_PORT=5432 -e POSTGRES_DB=dockethall -e POSTGRES_USER=dockethall -e POSTGRES_PASSWORD=testpassword \
  -e STORAGE_BACKEND=local -e COOKIE_SECURE=false -e ALLOW_DEFAULT_ADMIN_PASSWORD=true -e ALLOW_DEV_ENCRYPTION_KEY=true \
  -e RATE_LIMIT_ENABLED=false vo-api
docker run -d --name vo-web --network vo-net -p 127.0.0.1:8123:8080 vo-web
until curl -sf localhost:8123/api/health; do sleep 2; done

# The sample data
jar=$(mktemp)
curl -sf -c "$jar" -H 'X-Requested-With: fetch' -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin"}' localhost:8123/api/login
curl -sf -b "$jar" -H 'X-Requested-With: fetch' -X POST localhost:8123/api/backup/seed-demo
docker exec -i vo-db psql -q -v ON_ERROR_STOP=1 -U dockethall -d dockethall < e2e/a11y/sample.sql

VOICEOVER_APP_PORT=8123 e2e/voiceover/run-in-vm.sh    # every test
```

Do not run other test suites at the same time: on a Mac with 16 GB of memory, both can time out. The run saves
`e2e/voiceover/results.json`. Commit it. When you have finished, remove the copy:

```bash
docker rm -fv vo-web vo-api vo-db && docker network rm vo-net
```

A test that makes up a server's answer with `page.route` needs `test.use({ serviceWorkers: 'block' })`. Without it,
the app's service worker can send the real request, which is then saved.

| File | What it holds |
|---|---|
| `listening.js` | The checks. Each problem names its criterion and says what was heard. |
| `specs/01-planted-faults.spec.js` | Small pages with one planted fault each, and one page with none. |
| `specs/10` to `12` | Residents' tasks, the skip link, and controls on public and staff pages. |
| `specs/13` and `14` | Staff tasks, and the messages of staff forms. |
| `specs/15` | Reserving a spot, leaving without saving, trying again, confirming with Microsoft 365, and an agenda from start to end. |
| `results.json` | The last full run. The report reads it. Never edit it by hand. |

- What VoiceOver should say but does not is saved as a problem, and the test fails.
- A test that did not run counts as not tested.
- The report says when VoiceOver was used, on which macOS version and at which commit. Commit your changes first, build the copy from that commit, then run the tests. Otherwise the report says "plus uncommitted changes".
- Run them again before a release, and after changing a page's controls, skip link or messages.
- Windows screen readers, such as NVDA and JAWS, are not tested.
