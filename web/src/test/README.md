# Frontend tests

A test sits beside the code it covers:

| Folder | What goes in it |
|---|---|
| `src/modules/<feature>/__tests__/` | One feature's pages, tabs and helpers |
| `src/public/__tests__/` | The home page and the public pages that no single module owns |
| `src/admin/<screen>/__tests__/` | One screen of site administration |
| `src/core/__tests__/` | Shared components and helpers, the workspace around every page, and the pages everyone signed in has |
| `src/test/rules/` | Checks that read source files, for rules no rendered page could show |
| `src/test/` | Shared helpers and Vitest setup |

`src/core/__tests__/axeAudit.test.jsx` runs axe-core over a sample of pages across the app.
Tests that need a running site are in `e2e/`.

## Running them

From `web/`:

```bash
npm test                              # everything
npx vitest run src/modules/permits    # one folder
npx vitest run --sequence.shuffle     # random order, to find tests that depend on each other
```

## Writing one

- Name the file for the component (`BusyButton.test.jsx`) or the behavior (`publicLoadFailures.test.jsx`), never for a review, audit or ticket.
- Put an accessibility test with the component it checks.
- Every component is rendered inside the router (`library.jsx`). Open a page at its address with `render(<Page />, { at: '/app/agendas/3' })`, follow a link with `goTo`, and press Back with `goBack`.
- Render the component, act as a user would, and check what they see or what is sent. Add to `rules/` only when no rendered page could show the problem.
- Answer requests the way the API does: a field or value that `openapi.json` does not have fails the test. You may leave fields out. `{}` or `[]` stands for an empty answer of the right kind.
- After an `await`, wait for the focus too: `await waitFor(() => expect(box).toHaveFocus())`. ESLint asks for it. Where the focus must have stayed, compare the element with `document.activeElement`.
- Where an answer fills in a form that is already on screen, wait until a field has the new value before pressing Save. The text around the form can be there a moment earlier.
- Do not depend on today's date, or on another test having run first.

## Shared helpers

| File | Use it to |
|---|---|
| `fetch.js` | Build responses (`jsonResponse`, `reply`) and replace `fetch()` (`stubFetch`, `serveFetch`) |
| `api.js` | Answer calls to a mocked `api()` (`serveApi`) and read what was sent (`apiCalls`, `sentBodies`) |
| `checkAnswer.js` | Compare every stand-in answer with `openapi.json` (`checked` around a mocked `api()`; `fetch.js` does it by itself) |
| `filters.js` | Press each choice of a filter and compare its number with the rows shown (`expectNumbersToMatchRows`) |
| `unhandled.js` | Show refusals that only `ToastProvider` reports (`browserRejections`) |
| `sourceFiles.js` | Read source files for the checks in `rules/` |

`library.jsx` removes rendered components after each test and goes back to the address `/`. `useToast()` does nothing without a `ToastProvider`, so mock it only to check a message.
