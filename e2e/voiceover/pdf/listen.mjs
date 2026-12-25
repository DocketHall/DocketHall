// Inside the virtual machine: open PDFs in a Mac app, press VoiceOver's keys and write down what it says.
//   node pdf/listen.mjs <app> <steps> <outdir> <file.pdf>...
// Steps are comma separated, and "x*5" presses x five times. See STEPS for the names; any other name is one of
// Guidepup's VoiceOver keyboard commands. Two steps read a whole file: "walk" (Preview and Chrome, which must have
// a heading) and "pages" (Safari). run-pdf-in-vm.sh copies the files in and the notes out.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { voiceOver } from '@guidepup/guidepup';
import { Speech } from '../speech.js';

if (process.env.CI !== 'true') throw new Error('This starts VoiceOver. Run it only in a virtual machine, with CI=true.');
createRequire(import.meta.url)('@guidepup/guidepup/lib/constants.js').DEFAULT_TIMEOUT = 45_000;

const [app, steps, out, ...files] = process.argv.slice(2);
const command = (name) => () => voiceOver.perform(voiceOver.keyboardCommands[name], { capture: false });
const STEPS = {
  next: () => voiceOver.next({ capture: false }),
  prev: () => voiceOver.previous({ capture: false }),
  in: () => voiceOver.interact({ capture: false }),
  out: () => voiceOver.stopInteracting({ capture: false }),
  h: command('findNextHeading'),
  l: command('findNextLink'),
  t: command('findNextTable'),
  g: command('findNextGraphic'),
  down: command('moveDown'),
  all: command('readAllText'),
  tab: () => voiceOver.press('Tab', { capture: false }),
  windows: () => voiceOver.press('Control+Option+F2', { capture: false }),
  wait: () => new Promise((resolve) => { setTimeout(resolve, 10_000); }),
  rotor: () => voiceOver.press('Control+Option+U', { capture: false }),
  esc: () => voiceOver.press('Escape', { capture: false }),
  aright: () => voiceOver.press('ArrowRight', { capture: false }),
  adown: () => voiceOver.press('ArrowDown', { capture: false }),
};

const quit = () => { try { execFileSync('/usr/bin/pkill', ['-x', path.basename(app, '.app')]); } catch { /* it was not open */ } };
// A VoiceOver that is already on in the machine writes those settings again, so quit it first.
try { execFileSync('/usr/bin/osascript', ['-e', 'if application "VoiceOver" is running then tell application "VoiceOver" to quit']); } catch { /* it was off */ }
await new Promise((resolve) => { setTimeout(resolve, 8000); });
const speech = new Speech();
await speech.listen();
// VoiceOver leaves settings behind as it stops, Guidepup will not start over them, and it can be slow.
// Move them aside, as Guidepup's message asks, so that nothing is lost.
const folder = path.join(os.homedir(), 'Library/Group Containers/group.com.apple.VoiceOver/Library/Preferences');
const aside = path.join(os.homedir(), 'voiceover-left-settings', String(Date.now()));
for (let attempt = 1; ; attempt++) {
  for (const name of fs.existsSync(folder) ? fs.readdirSync(folder) : []) {
    if (!name.startsWith('com.apple.VoiceOver4.portable.')) continue;
    fs.mkdirSync(path.join(aside, String(attempt)), { recursive: true });
    fs.renameSync(path.join(folder, name), path.join(aside, String(attempt), name));
  }
  try {
    await voiceOver.start({ capture: 'initial', restoreUserScreenReader: false });
    break;
  } catch (error) {
    if (attempt === 3) throw error;
    console.log(`VoiceOver did not start: ${error.cause?.cause?.message || error.cause?.message || error.message}. Trying again.`);
  }
}
fs.mkdirSync(out, { recursive: true });
try {
  for (const file of files) {
    const lines = [`file: ${path.basename(file)}`, `app: ${app}`];
    const hear = async (label, action, options) => {
      let said;
      try { said = await speech.during(action, options); } catch (error) { said = [`(the key failed: ${error.message})`]; }
      lines.push(`[${label}] ${said.join(' / ')}`);
      return said.join(' / ');
    };
    quit();
    await hear('open', () => execFileSync('/usr/bin/open', /Chrom/.test(app) ? ['-F', '-a', app, '--args', '--no-first-run', '--no-default-browser-check', '--use-mock-keychain', file] : ['-F', '-a', app, file]), { quiet: 5000, limit: 30_000 });
    // "walk": go to the first heading, back to the top, then read every item, going into tables and lists.
    const same = (said, before) => said.replace(/ \/ You are currently.*/, '') === before;
    const readOn = async (name, inside) => {
      let before = null;
      let repeats = 0;
      for (let i = 0; i < 700 && repeats < 2; i++) {
        const said = await hear(name, STEPS[name], { quiet: 800 });
        repeats = same(said, before) ? repeats + 1 : 0;
        before = said.replace(/ \/ You are currently.*/, '');
        if (!inside && repeats === 0 && /\btable No selection\b|^content list( \/|$)/.test(said)) {
          await hear('in', STEPS.in, { quiet: 800 });
          await readOn('next', true);
          await hear('out', STEPS.out, { quiet: 800 });
        }
      }
    };
    // "pages": for a browser's PDF viewer. Find page 1, then go into each page in turn and read it.
    const readPages = async () => {
      let said = '';
      for (let i = 0; i < 25 && !/\bPage 1\b/.test(said); i++) said = await hear('next', STEPS.next);
      if (!/\bPage 1\b/.test(said)) return;
      for (let page = 1; page <= 60; page++) {
        await hear('in', STEPS.in);
        await readOn('next', false);
        await hear('out', STEPS.out);
        if (!new RegExp(`\\bPage ${page + 1}\\b`).test(await hear('next', STEPS.next))) return;
      }
    };
    for (const step of steps.split(',')) {
      if (step === 'pages') { await readPages(); continue; }
      if (step === 'walk') {
        await hear('h', STEPS.h);
        await readOn('prev', true);
        lines.push('--- from the top ---');
        await readOn('next', false);
        continue;
      }
      const [name, times = '1'] = step.split('*');
      const act = STEPS[name] || command(name);
      let last = null;
      let repeats = 0;
      for (let i = 0; i < Number(times); i++) {
        const said = await hear(name, act, name === 'all' ? { quiet: 6000, limit: 240_000 } : { quiet: 1200 });
        repeats = said === last ? repeats + 1 : 0;
        last = said;
        if (repeats === 3) break;  // at an end: it says the same thing again and again
      }
    }
    fs.writeFileSync(path.join(out, `${path.basename(file, '.pdf')}.txt`), `${lines.join('\n')}\n`);
    quit();
  }
} finally {
  await voiceOver.stop().catch(() => {});
  await speech.close();
}
