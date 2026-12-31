import { execFileSync } from 'node:child_process';
import fs from 'node:fs';

const FILE = new URL('./results.json', import.meta.url);
const key = (text) => text.replace(/[^a-z0-9.]+/gi, '_');

/**
 * Playwright reporter: saves the run as results.json, the evidence e2e/a11y/tools/generate_a11y_evidence.py reads.
 * It lists every test, also the ones that never ran, so that none can go missing.
 */
export default class SaveResults {
  onBegin(config, suite) {
    this.suite = suite;
  }

  onEnd() {
    const evidence = {};
    let browser;
    for (const test of this.suite.allTests()) {
      const result = test.results.at(-1);
      const notes = result?.annotations?.length ? result.annotations : test.annotations;
      const all = (type) => notes.filter((note) => note.type === type).map((note) => JSON.parse(note.description));
      const passed = result?.status === 'passed';
      const listened = all('browser').length > 0;  // VoiceOver started and the test began
      browser ??= all('browser')[0];

      for (const planted of all('fault')) {
        const heard = all('heard').flat();
        evidence[`fault-voiceover-${key(`${planted.criterion}-${planted.fault}`)}`] = { ...planted, way: 'screen reader', caught: passed && listened && heard.length > 0, heard };
      }
      const declared = all('criteria').flat();
      if (!declared.length || (passed && all('practice').length)) continue;  // a practice page is not one of DocketHall's
      let problems = all('problem');
      if (listened && !passed && !problems.length) {
        const why = (result?.error?.message || result?.status || '').replace(/\u001b\[[0-9;]*m/g, '').split('\n')[0];
        problems = declared.map((criterion) => ({ criterion, what: `The test did not finish: ${why}` }));
      }
      const criteria = [...new Set([...declared, ...problems.map((problem) => problem.criterion)])];
      // A test that stopped early says nothing about the rest of its criteria.
      const waiting = passed && listened ? [] : criteria.filter((criterion) => !problems.some((problem) => problem.criterion === criterion));
      evidence[`voiceover-${key(test.title)}`] = { state: test.title, criteria, problems, waiting };
    }
    const run = {
      tested: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
      macOS: execFileSync('sw_vers', ['-productVersion'], { encoding: 'utf8' }).trim(),
      browser: browser || 'none',
      commit: process.env.VOICEOVER_COMMIT || 'unknown',
      appBuilt: process.env.VOICEOVER_APP_BUILT || 'unknown',
      evidence,
    };
    fs.writeFileSync(FILE, `${JSON.stringify(run, null, 2)}\n`);
  }
}
