import { afterEach, describe, expect, it, vi } from 'vitest';
import { publicFetch, publicStream } from '../publicFetch.js';
import { setAfterWrite } from '../http.js';
import { reply } from '../../test/fetch.js';

const answer = (what) => {
  const fetchMock = typeof what === 'function' ? vi.fn(what) : vi.fn(async () => what);
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
};
const sent = (fetchMock) => fetchMock.mock.calls[0][1];

describe('publicFetch', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('only reads unless it is told otherwise', async () => {
    const asked = answer(reply({ a: 1 }));
    expect(await publicFetch('/api/x')).toEqual({ a: 1 });
    expect(sent(asked)).toEqual({ credentials: 'same-origin' });
  });

  it('sends a body as JSON with POST', async () => {
    const asked = answer(reply({}));
    await publicFetch('/api/x', { body: { a: 1 } });
    expect(sent(asked)).toMatchObject({
      method: 'POST', body: '{"a":1}', headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
    });
  });

  it.each([
    ['an accepted request', reply({}), { body: { a: 1 } }, 1],
    ['a refused request', reply({ detail: 'No' }, 400), { body: { a: 1 } }, 0],
    ['a question', reply({}), {}, 0],
    ['a check that saves nothing', reply({}), { body: { a: 1 }, saves: false }, 0],
  ])('says after %s whether what was typed is saved', async (_name, back, options, times) => {
    answer(back);
    const saved = vi.fn();
    setAfterWrite(saved);
    await publicFetch('/api/x', options).catch(() => {});
    setAfterWrite(null);
    expect(saved).toHaveBeenCalledTimes(times);
  });

  it('keeps another method', async () => {
    const asked = answer(reply({}));
    await publicFetch('/api/x', { method: 'PATCH', body: { a: 1 } });
    expect(sent(asked).method).toBe('PATCH');
  });

  it('marks a request without a body as its own, and names no type for it', async () => {
    const asked = answer(reply({}));
    await publicFetch('/api/x', { method: 'DELETE' });
    expect(sent(asked).headers).toEqual({ 'X-Requested-With': 'fetch' });
  });

  it('leaves the type of a file to the browser', async () => {
    const asked = answer(reply({}));
    const body = new FormData();
    await publicFetch('/api/x', { body });
    expect(sent(asked)).toMatchObject({ method: 'POST', body, headers: { 'X-Requested-With': 'fetch' } });
    expect(sent(asked).headers).not.toHaveProperty('Content-Type');
  });

  it('gives the reason of a refusal, its status and its detail', async () => {
    answer(reply({ detail: 'Closed.' }, 409));
    await expect(publicFetch('/api/x')).rejects.toMatchObject({ message: 'Closed.', status: 409, detail: 'Closed.' });
  });

  it('says the fallback when the server gives no reason', async () => {
    answer(new Response('<html>', { status: 502 }));
    await expect(publicFetch('/api/x', { fallback: 'Not sent.' })).rejects.toMatchObject({ message: 'Not sent.', status: 502 });
  });

  it('says the fallback when an accepted answer cannot be read', async () => {
    answer(new Response('<html>'));
    await expect(publicFetch('/api/x', { fallback: 'Not sent.' })).rejects.toThrow('Not sent.');
  });

  it('takes "nothing" for an answer', async () => {
    answer(reply(null));
    expect(await publicFetch('/api/x')).toBeNull();
  });

  it.each([[400, true], [404, true], [499, true], [500, false], [503, false]])('answers for a refusal but not for a fault: %s', async (status, stands) => {
    answer(reply({ detail: 'No.' }, status));
    const asked = publicFetch('/api/x', { ifRefused: [] });
    if (stands) expect(await asked).toEqual([]);
    else await expect(asked).rejects.toThrow('No.');
  });

  it('does not answer for a network that fails', async () => {
    answer(async () => { throw new TypeError('Failed to fetch'); });
    await expect(publicFetch('/api/x', { ifRefused: [] })).rejects.toThrow('Network error. Check your connection and try again.');
  });

  it('says that the page stopped asking, not that the network failed', async () => {
    const stop = new AbortController();
    answer(async () => { throw new DOMException('Stopped', 'AbortError'); });
    stop.abort();
    await expect(publicStream('/api/x', { signal: stop.signal })).rejects.toMatchObject({ name: 'AbortError' });
  });
});
