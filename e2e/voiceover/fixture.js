import fs from 'node:fs';
import { createRequire } from 'node:module';
import os from 'node:os';
import path from 'node:path';
import { voiceOver } from '@guidepup/guidepup';
import { applicationIdMap } from '@guidepup/playwright/lib/applicationIdMap.js';
import { navigateVoiceOverToWebContent } from '@guidepup/playwright/lib/navigateVoiceOverToWebContent.js';
import { expect, test as base } from '@playwright/test';
import { Speech } from './speech.js';

/**
 * VoiceOver leaves settings behind as it stops, and Guidepup will not start again over files it did not make.
 * They may be somebody's own, so remove them only on a Mac that is thrown away.
 */
function removeLeftSettings() {
  if (process.env.CI !== 'true') return;
  const folder = path.join(os.homedir(), 'Library/Group Containers/group.com.apple.VoiceOver/Library/Preferences');
  if (!fs.existsSync(folder)) return;
  for (const name of fs.readdirSync(folder).filter((file) => file.startsWith('com.apple.VoiceOver4.portable.'))) {
    fs.rmSync(path.join(folder, name), { recursive: true });
  }
}

// VoiceOver can take 15 seconds to start in a virtual machine. Guidepup stops waiting after 5 and stops VoiceOver.
createRequire(import.meta.url)('@guidepup/guidepup/lib/constants.js').DEFAULT_TIMEOUT = 45_000;

const STARTS = 2;

/** How a test tells save-results.js something. */
export const note = (type, value) => ({ type, description: JSON.stringify(value) });

/** For a test's details: the WCAG criteria it gives evidence for. */
export const evidenceFor = (...criteria) => ({ annotation: note('criteria', criteria) });

/**
 * Playwright's test with `voiceOver`, which presses its keys, and `speech`, which hears it.
 * One VoiceOver serves every test, because each start is slow. A failed test gets a new one.
 */
export const test = base.extend({
  // VoiceOver connects to the voice when it starts, so listen first.
  screenReader: [async ({}, use) => {
    const speech = new Speech();
    await speech.listen();
    for (let attempt = 1; ; attempt++) {
      removeLeftSettings();
      try {
        // Turning VoiceOver back on afterwards would collide with the next start.
        await voiceOver.start({ capture: 'initial', restoreUserScreenReader: false });
        break;
      } catch (error) {
        if (attempt === STARTS) throw error;
        console.log(`VoiceOver did not start: ${error.cause?.cause?.message || error.cause?.message || error.message}. Trying again.`);
      }
    }
    await use(speech);
    await voiceOver.stop().catch(() => {});
    await speech.close();
  }, { scope: 'worker', timeout: 240_000 }],

  speech: [async ({ screenReader }, use, testInfo) => {
    const from = screenReader.raw.length;
    await use(screenReader);
    await testInfo.attach('speech.json', { body: JSON.stringify(screenReader.raw.slice(from), null, 1), contentType: 'application/json' });
  }, { auto: true }],

  // About one page in 300 never finishes loading in the virtual machine, though the server sent all of it. Load it once
  // more then. Only the loading is tried again, never what VoiceOver says.
  page: async ({ page }, use) => {
    const goto = page.goto.bind(page);
    page.goto = async (address, options) => {
      try {
        return await goto(address, { timeout: 45_000, ...options });
      } catch (error) {
        if (error.name !== 'TimeoutError') throw error;
        console.log(`${address} did not finish loading. Trying again.`);
        return goto(address, { timeout: 45_000, ...options });
      }
    };
    await use(page);
  },

  voiceOver: async ({ speech, page, browser, browserName }, use, testInfo) => {
    // Finish hearing the page itself, so that the next thing said is about what the test does.
    voiceOver.navigateToWebContent = (options = {}) => speech.during(() => navigateVoiceOverToWebContent({
      voiceOver, page, applicationId: applicationIdMap[browserName], ...options,
    }));
    testInfo.annotations.push(note('browser', `${browserName === 'webkit' ? 'WebKit' : browserName} ${browser.version()}`));
    await use(voiceOver);
  },

  /** Save these problems for the report, and fail the test without stopping it. */
  report: async ({}, use, testInfo) => {
    await use((problems) => {
      testInfo.annotations.push(...problems.map((problem) => note('problem', problem)));
      expect.soft(problems).toEqual([]);
    });
  },
});

export { expect } from '@playwright/test';
