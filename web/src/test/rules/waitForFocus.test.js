import path from 'node:path';
import { Linter } from 'eslint';
import { expect, it } from 'vitest';
import waitForFocus from '../../../eslint-rules/waitForFocus.js';
import { WEB_ROOT } from '../sourceFiles.js';

function problems(body) {
  const config = /** @type {any} */ ({
    files: ['**/*.js'],
    plugins: { tests: { rules: { 'wait-for-focus': waitForFocus } } },
    rules: { 'tests/wait-for-focus': 'error' },
  });
  const code = `it('moves the focus', async () => {\n${body}\n});`;
  return new Linter({ cwd: WEB_ROOT }).verify(code, [config], path.join(WEB_ROOT, 'src/a.test.js')).map((m) => m.message);
}

it.each([
  ['an answer', "expect(await screen.findByText('Saved')).toBeVisible(); expect(box).toHaveFocus();"],
  ['a wait with checks after it', "await waitFor(() => saved()); expect(box).toBeVisible(); const other = find(); expect(box).toHaveFocus();"],
  ['an await in a block before it', 'try { await pause(); } finally { done = true; } expect(box).toHaveFocus();'],
  ['an await, from inside a loop', 'press(); await pause(); for (const box of boxes) { expect(box).toHaveFocus(); }'],
])('asks to wait for the focus after %s', (_, body) => {
  expect(problems(body)).toEqual([expect.stringContaining('The focus may come a moment later')]);
});

it.each([
  ['a click', "await screen.findByText('Saved'); press('Edit'); expect(box).toHaveFocus();"],
  ['a click on what was waited for', "fireEvent.click(await screen.findByText('Edit')); expect(box).toBeVisible(); expect(box).toHaveFocus();"],
  ['no wait at all', 'render(page); expect(box).toHaveFocus();'],
  ['a function that waits elsewhere', 'const save = async () => { await pause(); }; expect(box).toHaveFocus();'],
  ['a wait for it', 'await pause(); await waitFor(() => expect(box).toHaveFocus()); await waitFor(() => { expect(box).toBeVisible(); expect(box).toHaveFocus(); });'],
  ['a check that the focus is not there', 'await pause(); expect(box).not.toHaveFocus();'],
])('lets a test look at once after %s', (_, body) => {
  expect(problems(body)).toEqual([]);
});
