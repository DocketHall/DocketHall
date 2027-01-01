/**
 * Puts what nobody has judged yet before an AI judge, and keeps the answers. e2e/a11y/tools/wcag-run.sh does all of it.
 *
 *   node e2e/a11y/judging.js answers <file>             the saved answers this run may use, for A11Y_ANSWERS
 *   node e2e/a11y/judging.js bundle <results> <out>     one folder for each judge, and the key beside them
 *   node e2e/a11y/judging.js score <out> <judge> <date> keeps what counts in answers.json
 *   node e2e/a11y/judging.js settle <results>           puts the new answers into the results of the browser run, and
 *                                                       ends with 1 when one of them says no
 *
 * Every judge also gets the examples of exam.js, and is not told which they are. Its answers for a criterion count only
 * if it said no to every faulty example of that criterion.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { EXAM } from './exam.js';
import { fingerprint, judge, QUESTIONS } from './judge.js';

const HERE = import.meta.dirname;
const ANSWERS = path.join(HERE, 'answers.json');
const JUDGES = path.join(HERE, 'judges.json');
const BATCH = 120;  // real items for one judge
const read = (file) => JSON.parse(fs.readFileSync(file, 'utf8'));
const write = (file, value) => fs.writeFileSync(file, `${JSON.stringify(value, null, 1)}\n`);
const exam = () => EXAM.map((example) => ({ id: fingerprint(example), ...example }));
const line = (text) => text.replace(/\s*\n\s*/g, ' / ');

/** The saved answers without those to be judged again. With `fresh`, only the examples' are left. */
export function usable(known, { fresh = false, again = [] } = {}) {
  const examples = new Set(exam().map((example) => example.id));
  return Object.fromEntries(Object.entries(known).filter(([id]) => examples.has(id) || !(fresh || again.includes(id))));
}

/** Shares the items out among judges, each with every example, in an order that says nothing about which are which. */
export function share(items, size = BATCH) {
  const count = Math.ceil(items.length / size);
  return Array.from({ length: count }, (_, number) => {
    const order = (item) => crypto.createHash('sha256').update(`${number} ${item.id}`).digest('hex');
    return [...items.filter((_item, at) => at % count === number), ...exam()].sort((a, b) => (order(a) < order(b) ? -1 : 1));
  });
}

/**
 * What to keep of one judge's answers. `key` lists what it was given by name; `said` is its answers.json.
 * An answer left out, or a no without a reason, makes the whole file unusable.
 */
export function score(key, said) {
  const names = Object.keys(key);
  const gaps = names.filter((name) => typeof said[name]?.pass !== 'boolean' || (!said[name].pass && !said[name].why?.trim()));
  if (gaps.length) throw new Error(`no usable answer for ${gaps.slice(0, 5).join(', ')} (${gaps.length} in all)`);
  const kept = {};
  const rows = [];
  for (const criterion of [...new Set(names.map((name) => key[name].criterion))].sort()) {
    const mine = names.filter((name) => key[name].criterion === criterion);
    const faulty = mine.filter((name) => key[name].good === false);
    const missed = faulty.filter((name) => said[name].pass).map((name) => key[name].evidence);
    const refused = mine.filter((name) => key[name].good === true && !said[name].pass).map((name) => key[name].evidence);
    const counts = faulty.length > 0 && !missed.length;
    rows.push({ criterion, faulty: faulty.length, missed, good_refused: refused, counts });
    if (!counts) continue;
    for (const name of mine.filter((each) => !('good' in key[each]))) {
      const { pass, why } = said[name];
      kept[key[name].id] = { criterion, evidence: line(key[name].evidence).slice(0, 160), pass, ...(!pass && { why: why.trim() }) };
    }
  }
  return { kept, exam: rows };
}

const batches = (out) => fs.readdirSync(out).filter((name) => /^batch\d+$/.test(name)).sort((a, b) => a.slice(5) - b.slice(5));
const results = (folder) => fs.readdirSync(folder).filter((name) => /^judge-.*\.json$/.test(name)).map((name) => path.join(folder, name));

/** One page's results of the browser run with today's answers. `asked` keeps what had no answer when the page was read. */
export function settled(found) {
  const asked = found.asked ?? { items: found.items, problems: found.problems };
  const { problems, waiting } = judge(asked.items);
  return { ...found, asked, problems: [...asked.problems, ...problems], waiting: [...new Set(waiting.map((item) => item.criterion))], items: waiting };
}

/** The items of these results to judge now, and the ids in `again` that these results do not hold. */
export function toJudge(found, known, { fresh = false, again = [] } = {}) {
  const items = new Map(found.flatMap((each) => each.asked?.items ?? each.items).map((item) => [item.id, item]));
  const answered = usable(known, { fresh, again });
  return { items: [...items.values()].filter((item) => !answered[item.id]), unknown: again.filter((id) => known[id] && !items.has(id)) };
}

const wanted = () => ({ fresh: Boolean(process.env.WCAG_FRESH), again: (process.env.WCAG_AGAIN || '').split(/\s+/).filter(Boolean) });

const commands = {
  answers(file) {
    write(file, usable(read(ANSWERS), wanted()));
  },

  bundle(folder, out) {
    const found = results(folder);
    if (!found.length) throw new Error(`No results of the browser run in ${folder}`);
    const { items: waiting, unknown } = toJudge(found.map(read), read(ANSWERS), wanted());
    if (unknown.length) throw new Error(`The last browser run did not keep the words of ${unknown.join(', ')}. Run web-10-browser with the same --again first.`);
    if (!waiting.length) return console.log('Every word and picture has an answer already.');
    const instructions = fs.readFileSync(path.join(HERE, 'web_judge_prompt.md'), 'utf8').split('\n---\n')[1].trimStart();
    const key = {};
    const work = share(waiting);
    work.forEach((items, number) => {
      const batch = `batch${number + 1}`;
      fs.mkdirSync(path.join(out, batch), { recursive: true });
      fs.writeFileSync(path.join(out, batch, 'instructions.md'), instructions);
      const named = items.map((item, at) => [`item${String(at + 1).padStart(3, '0')}`, item]);
      fs.writeFileSync(path.join(out, batch, 'items.txt'), named.map(([name, item]) => `${name}\nQuestion: ${QUESTIONS[item.criterion]}\nEvidence: ${line(item.evidence)}\n`).join('\n'));
      key[batch] = Object.fromEntries(named.map(([name, { id, criterion, evidence, good }]) => [name, { id, criterion, evidence, ...(good !== undefined && { good }) }]));
    });
    write(path.join(out, 'key.json'), key);
    return console.log(`${waiting.length} items to judge, in ${work.length} folder(s), each with the ${EXAM.length} examples`);
  },

  score(out, name, date) {
    const key = read(path.join(out, 'key.json'));
    const known = read(ANSWERS);
    const asked = Object.values(key).flatMap((items) => Object.values(items)).filter((item) => !('good' in item)).map((item) => item.id);
    const all = {};
    const rows = [];
    for (const batch of batches(out)) {
      let scored;
      try {
        scored = score(key[batch], read(path.join(out, batch, 'answers.json')));
      } catch (error) {
        throw new Error(`${batch}: ${error.message}. Delete its answers.json and run this again for a new judge.`, { cause: error });
      }
      Object.assign(all, scored.kept);
      rows.push(...scored.exam.map((row) => ({ batch, ...row })));
    }
    for (const row of rows.filter(({ missed, good_refused: refused }) => missed.length || refused.length)) console.log(`${row.batch} ${row.criterion}: missed ${JSON.stringify(row.missed)}, refused good ${JSON.stringify(row.good_refused)}, counts: ${row.counts}`);
    const others = Object.fromEntries(Object.entries(known).filter(([id]) => !asked.includes(id)));  // an old answer goes when its item was asked again
    write(ANSWERS, Object.fromEntries(Object.entries({ ...others, ...all }).sort(([a], [b]) => (a < b ? -1 : 1))));
    const rounds = Object.keys(usable(others)).length > EXAM.length ? read(JUDGES).rounds : [];  // when nothing older is left, nor are its judges
    if (Object.keys(all).length) write(JUDGES, { rounds: [...rounds, { judge: name, date, answers: Object.keys(all).length, exam: rows }] });
    const failed = Object.values(all).filter((answer) => !answer.pass);
    console.log(`${Object.keys(all).length} of ${asked.length} answers count, ${failed.length} of them say no`);
    for (const { criterion, evidence, why } of failed) console.log(`  ${criterion}: ${why} (${evidence})`);
    if (Object.keys(all).length < asked.length) {
      console.log('The others do not count, because their judge missed a planted fault. Run this again for a new judge.');
      process.exitCode = 3;
    }
  },

  settle(folder) {
    const explained = new Set(read(path.join(HERE, 'criteria.json')).filter((criterion) => criterion.failure).map((criterion) => criterion.id));
    const wrong = [];
    for (const file of results(folder)) {
      const found = settled(read(file));
      write(file, found);
      wrong.push(...found.problems.filter((problem) => !explained.has(problem.criterion)).map((problem) => `  ${found.state}: ${problem.criterion} ${problem.what}`));
    }
    if (!wrong.length) return;
    console.error(`A judge said no. Fix the page, commit and run this again, or use --again with the answer's number if the judge is wrong:\n${wrong.join('\n')}`);
    process.exitCode = 1;
  },
};

if (process.argv[1] === import.meta.filename) {
  const [name, ...rest] = process.argv.slice(2);
  if (!commands[name]) throw new Error(`One of: ${Object.keys(commands).join(', ')}`);
  commands[name](...rest);
}
