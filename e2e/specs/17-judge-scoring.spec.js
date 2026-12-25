import { test, expect } from '@playwright/test';
import { EXAM } from '../a11y/exam.js';
import { fingerprint } from '../a11y/judge.js';
import { score, settled, share, toJudge, usable } from '../a11y/judging.js';

/** One title to judge, and the examples about titles. */
const real = { id: 'abc', criterion: '2.4.2', evidence: 'Title: Parks\nMain heading: Parks' };
const examples = EXAM.filter((example) => example.criterion === '2.4.2').map((example) => ({ id: fingerprint(example), ...example }));
const key = Object.fromEntries([real, ...examples].map((item, at) => [`item${at}`, item]));
/** What a judge says who is right about every example, with some answers changed. */
const said = (changes = {}) => ({
  ...Object.fromEntries(Object.entries(key).map(([name, item]) => [name, item.good === false ? { pass: false, why: 'It says nothing.' } : { pass: true, why: '' }])),
  ...changes,
});
const named = (good) => Object.keys(key).find((name) => key[name].good === good);

test('a judge that catches the planted fault is believed, and its answers to the examples are not kept', () => {
  expect(score(key, said()).kept).toEqual({ abc: { criterion: '2.4.2', evidence: 'Title: Parks / Main heading: Parks', pass: true } });
  expect(score(key, said({ item0: { pass: false, why: 'Which parks?' } })).kept.abc).toMatchObject({ pass: false, why: 'Which parks?' });
});

test('a judge that misses a planted fault is not believed about that criterion', () => {
  const { kept, exam } = score(key, said({ [named(false)]: { pass: true, why: '' } }));
  expect(kept).toEqual({});
  expect(exam).toMatchObject([{ criterion: '2.4.2', faulty: 1, counts: false }]);
});

test('a judge that refuses a good example is believed, and the report says so', () => {
  const { kept, exam } = score(key, said({ [named(true)]: { pass: false, why: 'Too short.' } }));
  expect(kept.abc.pass).toBe(true);
  expect(exam[0].good_refused).toHaveLength(1);
});

for (const [what, answer] of [['is missing', undefined], ['says no without a reason', { pass: false, why: ' ' }], ['is a word', { pass: 'yes' }]]) {
  test(`answers are refused when one ${what}`, () => {
    expect(() => score(key, said({ item0: answer }))).toThrow(/no usable answer for item0/);
  });
}

test('every judge gets every example, and each item goes to one judge', () => {
  const items = Array.from({ length: 5 }, (_, at) => ({ id: `id${at}`, criterion: '2.4.4', evidence: `Link ${at}` }));
  const work = share(items, 2);
  expect(work).toHaveLength(3);
  for (const each of work) expect(each.filter((item) => 'good' in item)).toHaveLength(EXAM.length);
  expect(work.flat().filter((item) => !('good' in item)).map((item) => item.id).sort()).toEqual(items.map((item) => item.id));
});

test('a page keeps what was asked about it, so that an answer can be asked for again', () => {
  const known = EXAM.find((example) => example.good === false);  // an item that answers.json says no to
  const item = { id: fingerprint(known), criterion: known.criterion, evidence: known.evidence };
  const page = { state: '/', problems: [], items: [item], waiting: [item.criterion] };
  const once = settled(page);
  expect(once).toMatchObject({ items: [], waiting: [], problems: [{ criterion: item.criterion }] });
  expect(settled(once).problems).toHaveLength(1);
  const mine = { ...once, asked: { items: [real], problems: [] } };
  expect(toJudge([mine], { abc: { pass: false } }).items).toEqual([]);
  expect(toJudge([mine], { abc: { pass: false } }, { again: ['abc'] }).items).toEqual([real]);
  expect(toJudge([mine], { abc: {}, gone: {} }, { again: ['gone'] }).unknown).toEqual(['gone']);
});

test('a new round leaves out old answers, but never the examples', () => {
  const example = fingerprint(EXAM[0]);
  const known = { abc: { pass: true }, def: { pass: true }, [example]: { pass: true } };
  expect(Object.keys(usable(known, { again: ['abc'] })).sort()).toEqual([example, 'def'].sort());
  expect(Object.keys(usable(known, { fresh: true }))).toEqual([example]);
});
