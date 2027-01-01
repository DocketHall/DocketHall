/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import { api, formatApiError, formatDate, formatDateOnly, formatLocalDate, formatMoney, formatTime, todayIso } from '../api.js';
import { fieldFromLoc, missingError, plainValidationMessage, setQuestionHandler, setReauthHandler } from '../http.js';

describe('core/api helpers', () => {
  beforeEach(() => {
    globalThis.fetch = vi.fn();
  });

  it('returns YYYY-MM-DD from todayIso()', () => {
    expect(todayIso()).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it('parses JSON response on 200 and throws structured error on failure', async () => {
    globalThis.fetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: { get: () => 'application/json' },
      json: async () => ({ status: 'ok' }),
    });
    const ok = await api('/api/health');
    expect(ok).toEqual({ status: 'ok' });

    globalThis.fetch.mockResolvedValueOnce({
      ok: false,
      status: 400,
      statusText: 'Bad Request',
      headers: { get: () => 'application/json' },
      json: async () => ({ detail: 'Invalid slug' }),
    });
    await expect(api('/api/test')).rejects.toThrow(/Invalid slug/i);
  });
});

describe('request bodies', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

  it('api() automatically serializes plain object bodies as valid JSON', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(jsonResponse({ ok: true }));
    await api('/api/test', { method: 'POST', body: { a: 1, b: 'two' } });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [, opts] = fetchSpy.mock.calls[0];
    expect(typeof opts.body).toBe('string');
    expect(JSON.parse(opts.body)).toEqual({ a: 1, b: 'two' });
  });

  it.each([
    ['a form', () => new FormData()], ['a file', () => new Blob(['x'])], ['text', () => '{"a":1}'],
  ])('sends %s as it is', async (_, made) => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(jsonResponse({ ok: true }));
    const body = made();
    await api('/api/test', { method: 'POST', body, headers: { 'X-More': '1' } });
    const [, opts] = fetchSpy.mock.calls[0];
    expect(opts.body).toBe(body);
    // The server takes a change only with the first; the browser itself says what type a form is.
    expect(opts.headers).toEqual({ 'X-Requested-With': 'fetch', 'X-More': '1', ...(body instanceof FormData ? {} : { 'Content-Type': 'application/json' }) });
  });
});

describe('refusals', () => {
  const refused = (status, detail) => vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
    detail === undefined ? new Response('<html>', { status }) : new Response(JSON.stringify({ detail }), { status }),
  );
  afterEach(() => vi.restoreAllMocks());

  it('say that a file is too large when the web server turned it away', async () => {
    refused(413);
    await expect(api('/api/test')).rejects.toMatchObject({ message: 'The file is too large.', status: 413 });
  });

  it('say something when there is no reason', async () => {
    refused(500);
    await expect(api('/api/test')).rejects.toMatchObject({ message: 'Request failed', status: 500 });
  });

  it('keep the fields that were refused', async () => {
    const detail = [{ loc: ['body', 'title'], msg: 'Field required' }];
    refused(422, detail);
    await expect(api('/api/test')).rejects.toMatchObject({ message: 'Title: this is required', detail });
  });
});

describe('the words of the library that checks what is sent', () => {
  it.each([
    ['Field required', 'This is required'],
    ['String should have at most 1 character', 'Use 1 characters or fewer'],
    ['String should have at most 64 characters', 'Use 64 characters or fewer'],
    ['String should have at least 1 character', 'This is required'],
    ['String should have at least 12 characters', 'Enter at least 12 characters'],
    ['Input should be less than or equal to 180', 'Must be 180 or less'],
    ['Input should be greater than or equal to 10', 'Must be 10 or more'],
    ['Input should be less than 180', 'Must be less than 180'],
    ['Input should be greater than 10', 'Must be more than 10'],
    ['Input should be a valid integer, unable to parse string as an integer', 'Enter a whole number'],
    ['Input should be a valid number, unable to parse string as a number', 'Enter a number'],
    ['Input should be a valid decimal', 'Enter a number'],
    ['Input should be a valid date or datetime, input is too short', 'Enter a valid date'],
    ['Input should be a valid datetime', 'Enter a valid date'],
    ['Input should be a valid time', 'Enter a valid time'],
    ['Input should be a valid string', 'This value is not valid'],
  ])('are put plainly: %s', (stock, plain) => {
    expect(plainValidationMessage(stock)).toEqual({ text: plain, stock: true });
  });

  it.each([
    'The note says: Field required', 'Field required for a permit', 'A title String should have at most 5 characters',
    'String should have at most 5 characters here', 'Note: String should have at least 5 characters', 'String should have at least 5 characters here',
    'Note: Input should be less than 5', 'Note: Input should be greater than 5', 'Note: Input should be a valid integer',
    'Note: Input should be less than or equal to 5', 'Note: Input should be greater than or equal to 5', 'Note: Input should be a valid number',
    'Note: Input should be a valid date', 'Note: Input should be a valid time', 'Note: Input should be a valid string',
  ])('do not replace our own: %s', (own) => {
    expect(plainValidationMessage(`Value error, ${own}`)).toEqual({ text: own, stock: false });
  });

  it('name the field of a check that a form makes itself', () => {
    expect(missingError('payer_name')).toMatchObject({ message: 'This is required', status: 0, detail: [{ loc: ['body', 'payer_name'], msg: 'This is required' }] });
  });
});

describe('a dialog that is gone', () => {
  const answering = (status, body) => vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify(body), { status }));
  afterEach(() => vi.restoreAllMocks());

  it.each([
    ['the password', setReauthHandler, 403, { detail: 'Recent password confirmation required' }],
    ['an answer', setQuestionHandler, 409, { detail: 'Sure?', question: { key: 'a', seen: '1' } }],
  ])('is not asked for %s, while the one that took its place is', async (_, register, status, body) => {
    answering(status, body);
    const [first, second] = [vi.fn(async () => null), vi.fn(async () => null)];
    const removeFirst = register(first);
    const removeSecond = register(second);
    removeFirst();
    await expect(api('/api/test')).rejects.toThrow();
    expect([first, second].map((asked) => asked.mock.calls.length)).toEqual([0, 1]);
    removeSecond();
    await expect(api('/api/test')).rejects.toMatchObject({ status, message: body.detail });
    expect(second).toHaveBeenCalledTimes(1);
  });

  it('is shown once for two requests that need the password together', async () => {
    answering(403, { detail: 'Recent password confirmation required' });
    const ask = vi.fn(async () => false);
    const remove = setReauthHandler(ask);
    await Promise.allSettled([api('/api/a'), api('/api/b')]);
    expect(ask).toHaveBeenCalledTimes(1);
    remove();
  });

  it('asks nothing when another refusal has the same status', async () => {
    const ask = vi.fn(async () => null);
    const removals = [setReauthHandler(ask), setQuestionHandler(ask)];
    for (const status of [403, 409]) {
      answering(status, { detail: 'No' });
      await expect(api('/api/test')).rejects.toMatchObject({ status, message: 'No' });
      answering(status === 403 ? 409 : 403, { detail: [{ msg: 'Recent password confirmation required' }] });
      await expect(api('/api/test')).rejects.toThrow('Recent password confirmation required');
    }
    answering(400, { detail: 'Recent password confirmation required', question: { key: 'a' } });
    await expect(api('/api/test')).rejects.toMatchObject({ status: 400 });
    expect(ask).not.toHaveBeenCalled();
    removals.forEach((remove) => remove());
  });

  it('stops asking a server that never has enough answers', async () => {
    answering(409, { detail: 'Again?', question: { key: 'a', seen: '1' } });
    const ask = vi.fn(async () => '');
    const remove = setQuestionHandler(ask);
    await expect(api('/api/test')).rejects.toMatchObject({ status: 409 });
    expect(ask).toHaveBeenCalledTimes(5);
    remove();
  });
});

describe('the field that an error is about', () => {
  it.each([
    [['body', 'title'], 'title'], [['query', 'q'], 'q'], [['body', 'body'], 'body'], [['body', 'items', 0, 'label'], 'label'],
    [['title'], 'title'], [['body'], ''], [[], ''], [undefined, ''],
  ])('is the last name of %j', (loc, field) => {
    expect(fieldFromLoc(loc)).toBe(field);
  });
});

describe('formatApiError', () => {
  it('turns validation error lists into text', () => {
    expect(formatApiError({ detail: [{ msg: 'Value error, Please enter a valid email address' }, { msg: 'Field required' }] }))
      .toBe('Please enter a valid email address; This is required');
    expect(formatApiError({ detail: [
      { loc: ['body', 'longitude'], msg: 'Input should be less than or equal to 180' },
      { loc: ['body', 'reporter_name'], msg: 'String should have at most 200 characters' },
      { loc: ['body', 'reporter_email'], msg: 'Value error, Please enter a valid email address' },
    ] })).toBe('Longitude: must be 180 or less; Reporter name: use 200 characters or fewer; Please enter a valid email address');
    expect(formatApiError({ detail: [{ loc: ['body', 'late_penalty_pct'], msg: 'Input should be less than or equal to 100' }] }))
      .toBe('Late penalty percent: must be 100 or less');
    expect(formatApiError({ detail: [{ loc: ['body', 'a'], msg: 'String should have at least 1 character' }, { loc: ['body', 'b'], msg: 'String should have at least 8 characters' }] }))
      .toBe('A: this is required; B: enter at least 8 characters');
    expect(formatApiError({ detail: { message: 'Too late' } })).toBe('Too late');
    expect(formatApiError({ detail: ['One', { odd: 1 }, 'One', 'Two'] })).toBe('One; Two');
    expect(formatApiError({ detail: 'Nope' })).toBe('Nope');
    expect(formatApiError({ detail: [{ odd: 1 }] }, 'Failed')).toBe('Failed');
    expect(formatApiError({}, 'Failed')).toBe('Failed');
    expect(formatApiError(null, 'Failed')).toBe('Failed');
  });
});

describe('formatDateOnly', () => {
  it('shows the same calendar day in every time zone', () => {
    const expected = '21 Dec 2026';
    expect(formatDateOnly('2026-12-21')).toBe(expected);
    expect(formatDate('2026-12-21')).toBe(expected);
    expect(formatDateOnly('')).toBe('');
    expect(formatDateOnly('TBD')).toBe('TBD');
  });

  it('is followed by a 24-hour clock for a moment', () => {
    expect(formatDate(new Date(2027, 0, 6, 18, 0).toISOString())).toBe('6 Jan 2027, 6:00 PM');
    expect(formatLocalDate(new Date(2027, 8, 30, 0, 5).toISOString())).toBe('30 Sep 2027');
  });

  it('shows times however they were typed', () => {
    expect(['6:30 PM', '12:05 AM', '18:00', 'Noon', '', null].map(formatTime)).toEqual(['6:30 PM', '12:05 AM', '6:00 PM', 'Noon', '', '']);
  });
});

describe('formatMoney', () => {
  it('always shows a thousands separator and two decimals', () => {
    expect([1234.5, '65', 0, -3, null].map(formatMoney)).toEqual(['$1,234.50', '$65.00', '$0.00', '-$3.00', '$0.00']);
  });
});
