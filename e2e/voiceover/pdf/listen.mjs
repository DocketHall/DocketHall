// Inside the virtual machine: open PDFs in a Mac app, press VoiceOver's keys and write down what it says.
//   node pdf/listen.mjs <app> <parts> <outdir> <file.pdf>...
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

const [app, parts, out, ...files] = process.argv.slice(2);
const command = (name) => () => voiceOver.perform(voiceOver.keyboardCommands[name], { capture: false });
const STEPS = {
  chooser: () => voiceOver.press('Control+Option+I', { capture: false }),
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
const chrome = /Chrom/.test(app);
const safari = app === 'Safari';
const strip = (said) => said.replace(/ \/ You are currently.*/, '').replace(/^You are currently[^/]*\/ /, '');
const container = (said) => /table No selection\b|(^|\/ |In )content list( \(\d+ of \d+\))?$|In content list group \(\d+ of \d+\)$|^group \(\d+ of \d+\)$/.test(strip(said));
try {
  for (const file of files) {
    const target = path.join(out, `${path.basename(file, '.pdf')}.txt`);
    fs.writeFileSync(target, `file: ${path.basename(file)}\napp: ${app}\nparts: ${parts}\n`);
    const note = (line) => fs.appendFileSync(target, `${line}\n`);
    const hear = async (label, action, options) => {
      let said;
      try { said = await speech.during(action, options); } catch (error) { said = [`(the key failed: ${error.message})`]; }
      note(`[${label}] ${said.join(' / ')}`);
      return said.join(' / ');
    };
    const key = (name, quiet = 900) => hear(name, STEPS[name] || command(name), { quiet });
    // Every part starts clean: a new copy of the file (Preview remembers the page of one it has seen),
    // no old Safari tabs, and a new Chrome profile (no "Restore pages?" bar).
    const bytes = fs.readFileSync(file);
    const open = async () => {
      quit();
      await new Promise((resolve) => { setTimeout(resolve, 2000); });
      const copy = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'heard-')), path.basename(file));
      fs.writeFileSync(copy, bytes);
      if (safari) {
        const data = path.join(os.homedir(), 'Library/Containers/com.apple.Safari/Data/Library/Safari');
        for (const name of ['SafariTabs.db', 'SafariTabs.db-wal', 'SafariTabs.db-shm']) {
          try { fs.rmSync(path.join(data, name), { force: true }); } catch (error) { console.log(error.message); }
        }
      }
      const flags = ['--no-first-run', '--no-default-browser-check', '--use-mock-keychain', '--hide-crash-restore-bubble'];
      if (chrome) flags.push(`--user-data-dir=${fs.mkdtempSync(path.join(os.tmpdir(), 'chrome-'))}`);
      await hear('open', () => execFileSync('/usr/bin/open', chrome ? ['-F', '-n', '-a', app, '--args', ...flags, copy] : ['-F', '-a', app, copy]), { quiet: 5000, limit: 30_000 });
      if (chrome) await key('wait');
    };
    // Safari: the document is behind the toolbar and the tab bar; find page 1.
    const findPage = async () => {
      let said = '';
      for (let i = 0; i < 25 && !/\bPage 1\b/.test(said); i++) said = await key('next');
      return /\bPage 1\b/.test(said);
    };
    // Press a key until it says the same thing `same` times running, at most `max` times.
    const until = async (name, max, same = 2) => {
      let before = null;
      let repeats = 0;
      for (let i = 0; i < max && repeats < same; i++) {
        const said = strip(await key(name));
        repeats = said === before ? repeats + 1 : 0;
        before = said;
      }
    };
    let steps = 0;
    const level = async (depth) => {
      let before = null;
      let repeats = 0;
      while (steps++ < 1200 && repeats < 2) {
        const said = await hear('next', STEPS.next, { quiet: 800 });
        repeats = strip(said) === before ? repeats + 1 : 0;
        before = strip(said);
        if (repeats === 0 && depth < 6 && container(said) && (safari || (depth === 0 && /table No selection/.test(strip(said))))) await dive(depth + 1);
      }
    };
    const dive = async (depth) => {
      const said = await hear('in', STEPS.in, { quiet: 800 });
      if (safari && depth < 6 && container(said) && !/table No selection/.test(said)) await dive(depth + 1);
      await level(depth);
      await hear('out', STEPS.out, { quiet: 800 });
    };
    let extra = '';
    const PART = {
      // Named steps, for trying things: do:h,next*3
      steps: async () => {
        note('=== steps ===');
        await open();
        for (const step of extra.split(',')) {
          const [name, times = '1'] = step.split('*');
          for (let i = 0; i < Number(times); i++) await key(name, 1500);
        }
      },
      // Every item in order, going into tables and lists.
      read: async () => {
        note('=== full read-through ===');
        await open();
        steps = 0;
        if (safari) {
          if (!await findPage()) { note('(page 1 was not found)'); return; }
          for (let page = 1; page <= 30; page++) {
            await dive(1);
            if (!new RegExp(`\\bPage ${page + 1}\\b`).test(await key('next'))) break;
          }
        } else {
          // Chrome can be late in building the PDF's words.
          let found = await key('h');
          for (let again = 0; again < 2 && /Heading not found/.test(found); again++) { await key('wait'); found = await key('h'); }
          await until('prev', 80);
          note('--- from the top ---');
          await level(0);
        }
      },
      title: async () => {
        note('=== title: window chooser ===');
        await open();
        await hear('windows', STEPS.windows, { quiet: 2000 });
        await key('esc');
      },
      // The rotor: every menu it offers, and every entry in the lists that matter.
      lists: async () => {
        note('=== rotor lists ===');
        await open();
        if (safari) { if (await findPage()) await key('in'); }
        await key('h');
        let said = await hear('rotor', STEPS.rotor, { quiet: 1500 });
        const seen = new Set();
        for (let menu = 0; menu < 12; menu++) {
          const name = (said.match(/([A-Z][A-Za-z ]*? [Mm]enu)\b/) || [])[1];
          if (!name || seen.has(name)) break;
          seen.add(name);
          if (/Heading|Link|Table|List|Image|Graphic|Landmark/i.test(name) && !/No items/.test(said)) await until('adown', 90, 2);
          said = await hear('aright', STEPS.aright, { quiet: 1500 });
        }
        note(`(rotor menus offered: ${[...seen].join(', ') || 'none'})`);
        await key('esc');
        // Safari's rotor offers no lists for a PDF. The Item Chooser, narrowed by a typed word, is the nearest thing.
        if (safari) {
          for (const word of ['heading', 'link', 'table', 'image']) {
            note(`--- Item Chooser, typed: ${word} ---`);
            await key('chooser', 2000);
            await hear('type', () => voiceOver.type(word, { capture: false }), { quiet: 2000 });
            await until('adown', 60, 2);
            await key('esc');
          }
        }
      },
      // "Next heading", "next link" and "next picture", from the start of the file.
      jumps: async () => {
        // Left out after the first Safari file: the Item Chooser lists cover headings and links, and pressing
        // past the last one left Safari not responding.
        if (safari && process.env.JUMPS !== 'true') { note('(next heading, next link and next picture: not pressed)'); return; }
        for (const [name, max] of [['h', 40], ['l', 30], ['g', 12]]) {
          note(`=== jumps: ${{ h: 'next heading', l: 'next link', g: 'next picture' }[name]} ===`);
          await open();
          if (safari) { if (await findPage()) await key('in'); }
          await until(name, max);
        }
      },
      // In each table: along the first row, down the last column, back along the last row, up the first column.
      // Chrome: "next table" stays in the first table, so read on to each table and go into it there.
      chrometables: async () => {
        note('=== table moves ===');
        await open();
        await key('h');
        await until('prev', 80);
        let before = null;
        let repeats = 0;
        let found = 0;
        for (let i = 0; i < 700 && repeats < 2 && found < 8; i++) {
          const said = strip(await key('next'));
          repeats = said === before ? repeats + 1 : 0;
          before = said;
          if (repeats || !/table \d+ columns/.test(said)) continue;
          note(`--- table ${++found} ---`);
          await key('in', 2000);
          await until('down', 60, 1);
          for (let back = 0; back < 3; back++) await key('prev');
          await until('moveUp', 20, 1);
          // Stepping out would jump past the rest of the page, so read on to the end of this table.
          for (let k = 0; k < 60; k++) if (/end of table/.test(await key('next'))) break;
          before = null;
        }
        if (!found) note('(no table found)');
      },
      tables: async () => {
        note('=== table moves ===');
        await open();
        if (safari) { if (await findPage()) await key('in'); }
        // In Chrome, "next table" finds nothing until the cursor is inside the document.
        if (chrome) await key('h');
        let before = null;
        // Chrome stays on the last table when asked for the next, so take the count from the read-through.
        const counted = (fs.readFileSync(target, 'utf8').match(/^\[next\] .*table \d+ columns/gm) || []).length;
        const most = chrome && counted ? Math.min(counted, 8) : 8;
        for (let n = 1; n <= most; n++) {
          note(`--- table ${n} ---`);
          const found = strip(await key('t', 2500));
          if (/Last table|table not found|^$/i.test(found) || (!/table/i.test(found) && found === before)) { note('(no further table found)'); break; }
          before = found;
          // Sometimes "next table" already lands on the first cell, and there is nothing to go into.
          const inside = / cell /.test(found) ? found : await key('in', 2000);
          if (!/table|column|cell|row \d/i.test(inside)) { note('(could not go into it)'); continue; }
          // Down and up by column; along the rows is in the read-through.
          await until('down', 14, 1);
          await key('next');
          await until('moveUp', 14, 1);
          await key('next');
          await until('down', 14, 1);
          for (let i = 0; i < 3; i++) await key('prev');
          await until('moveUp', 14, 1);
          await key('out');
        }
      },
    };
    for (const part of parts.split('+')) {
      if (part.startsWith('do:')) { extra = part.slice(3); try { await PART.steps(); } catch (error) { note(error.message); } continue; }
      try { await PART[part](); } catch (error) { note(`(part ${part} failed: ${error.message})`); }
    }
    note('=== end ===');
    console.log(`HEARD ${path.basename(file)}`);
    quit();
  }
} finally {
  await voiceOver.stop().catch(() => {});
  await speech.close();
}
