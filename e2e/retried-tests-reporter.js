import { appendFileSync } from 'node:fs';
import { stripVTControlCharacters } from 'node:util';

/**
 * In CI a test that fails is tried once more, and the job stays green when it passes then. This names those tests
 * in the summary of the job and as warnings, with what went wrong the first time: the report with the trace is
 * kept only for a job that failed.
 */
export default class RetriedTestsReporter {
  onBegin(_config, suite) {
    this.suite = suite;
  }

  onEnd() {
    const retried = this.suite.allTests().filter((test) => test.outcome() === 'flaky');
    if (!retried.length || !process.env.GITHUB_STEP_SUMMARY) return;
    const lines = ['### Browser tests that needed a second try', '', 'Open an issue for a test that is here twice in a week.', ''];
    for (const test of retried) {
      const name = test.titlePath().filter(Boolean).join(' › ');
      const first = test.results.find((result) => result.status !== test.expectedStatus);
      const error = stripVTControlCharacters(first?.error?.message ?? first?.status ?? '').trim();
      lines.push(`- ${code(name)}`, '', ...error.split('\n').map((line) => `      ${line}`), '');
      console.log(`::warning title=Needed a second try::${escaped(name)}`);
    }
    appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${lines.join('\n')}\n`);
  }

  printsToStdio() {
    return false;
  }
}

const code = (text) => `\`${text.replaceAll('`', "'")}\``;

/** For a command of GitHub Actions, which ends at the end of the line. */
const escaped = (text) => text.replaceAll('%', '%25').replaceAll('\r', '%0D').replaceAll('\n', '%0A');
