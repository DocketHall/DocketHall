import { expect } from '@playwright/test';
import { loginAsAdmin } from '../fixtures/auth.js';
import { prepare } from './checks.js';
import { address, samples } from './samples.js';

/** Open a page from states.js as the person it is for. */
export async function openState(page, state) {
  await prepare(page.context());
  if (state.as === 'staff') await loginAsAdmin(page);
  else if (state.as !== 'public') await page.context().addCookies(samples().accounts[state.as]);
  await page.goto(address(state.url), { waitUntil: 'networkidle' });
  // A page that is turned off, gone or refused would pass every check.
  await expect(page.getByRole('heading', { name: /not found|no access|not allowed/i })).toHaveCount(0);
  // Words that only the real record has, where an empty page or an overview would look just as good.
  if (state.shows) await expect(page.getByText(state.shows).first()).toBeVisible();
  await state.open?.(page);
}
