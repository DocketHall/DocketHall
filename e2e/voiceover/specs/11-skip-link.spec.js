import { evidenceFor, test } from '../fixture.js';
import { hearSkipLink } from '../listening.js';
import { signIn } from '../sign-in.js';

test.describe('the skip link reaches the main content', evidenceFor('2.4.1'), () => {
  for (const [name, address, staff] of [
    ['home page', '/'], ['records page', '/records'], ['city code', '/code'],
    ['staff users page', '/app/users', true], ['staff modules page', '/app/modules', true],
  ]) {
    test(`skip link: ${name}`, async ({ page, voiceOver, speech, report }) => {
      if (staff) await signIn(page);
      await page.goto(address, { waitUntil: 'networkidle' });
      await voiceOver.navigateToWebContent();
      report(await hearSkipLink(page, voiceOver, speech));
    });
  }
});
