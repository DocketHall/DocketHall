/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import { act, renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fullPages, refresh, together, useLoaded, useLoadedPages, useSettled, loadForSomebodyElse } from '../loaded.js';

const load = vi.fn();
const show = (address, options) => renderHook(({ at }) => useLoaded('one', at, load, options), { initialProps: { at: address } });

/** Answers in the order the test chooses, whatever the order of the requests. */
function answersByHand() {
  const waiting = {};
  load.mockImplementation((address) => new Promise((resolve, reject) => { waiting[address] = { resolve, reject }; }));
  return waiting;
}

beforeEach(() => { load.mockReset(); });

describe('what a page has loaded', () => {
  it('is asked for once when two parts of the page need it', async () => {
    load.mockResolvedValue('Oak Park');
    const first = show('/api/a');
    const second = show('/api/a');
    await waitFor(() => expect(second.result.current.data).toBe('Oak Park'));
    expect(first.result.current.data).toBe('Oak Park');
    expect(load).toHaveBeenCalledOnce();
  });

  it('is shown at once when the page opens again, and asked for again behind it', async () => {
    load.mockResolvedValueOnce('old').mockResolvedValueOnce('new');
    const before = show('/api/a');
    await waitFor(() => expect(before.result.current.data).toBe('old'));
    before.unmount();
    const { result } = show('/api/a');
    expect(result.current).toMatchObject({ data: 'old', loading: false, asking: true });
    await waitFor(() => expect(result.current.data).toBe('new'));
  });

  it('is never the late answer to an older question', async () => {
    const waiting = answersByHand();
    const { result, rerender } = show('/api/a?q=el');
    rerender({ at: '/api/a?q=elm' });
    await act(async () => waiting['/api/a?q=elm'].resolve('elm'));
    await act(async () => waiting['/api/a?q=el'].resolve('el'));
    await waitFor(() => expect(result.current.data).toBe('elm'));
  });

  it('stays when a reload fails, and the failure is said', async () => {
    load.mockResolvedValueOnce('here').mockRejectedValueOnce(new Error('The city did not answer.')).mockResolvedValueOnce('again');
    const { result } = show('/api/a');
    await waitFor(() => expect(result.current.data).toBe('here'));
    await act(() => result.current.reload());
    await waitFor(() => expect(result.current).toMatchObject({ data: 'here', error: 'The city did not answer.', loading: false }));
    await act(() => result.current.reload());
    await waitFor(() => expect(result.current).toMatchObject({ data: 'again', error: '' }));
  });

  it('is asked for once more only by a retry after a failure', async () => {
    load.mockRejectedValue(Object.assign(new Error('x'), { message: '' }));
    const { result } = show('/api/a', { fallback: 'No list today.' });
    await waitFor(() => expect(result.current.error).toBe('No list today.'));
    expect(load).toHaveBeenCalledOnce();
  });

  it('is nothing, and nothing is asked, without an address', () => {
    const { result } = show(null);
    expect(result.current).toMatchObject({ data: undefined, loading: false, error: '' });
    expect(load).not.toHaveBeenCalled();
  });

  it('gives way to an empty page when the address changes, unless it is kept', async () => {
    const waiting = answersByHand();
    const plain = show('/api/a');
    const kept = show('/api/a', { keep: true });
    await act(async () => waiting['/api/a'].resolve('one'));
    await waitFor(() => expect([plain.result.current.data, kept.result.current.data]).toEqual(['one', 'one']));
    plain.rerender({ at: '/api/b' });
    kept.rerender({ at: '/api/b' });
    expect(plain.result.current).toMatchObject({ data: undefined, loading: true });
    expect(kept.result.current).toMatchObject({ data: 'one', asking: true, stale: true, loading: false });
  });

  it('is still the last answer when it is kept and the next one does not come', async () => {
    load.mockResolvedValueOnce('one').mockRejectedValueOnce(new Error('Busy.')).mockResolvedValueOnce('two');
    const { result, rerender } = show('/api/a', { keep: true });
    await waitFor(() => expect(result.current.data).toBe('one'));
    rerender({ at: '/api/b' });
    await waitFor(() => expect(result.current).toMatchObject({ data: 'one', error: 'Busy.', stale: true, loading: false }));
    await act(() => result.current.reload());
    expect(result.current).toMatchObject({ data: 'two', error: '', stale: false });
  });

  it('is gone, even when it was kept, once somebody else signs in', async () => {
    load.mockResolvedValueOnce('mine');
    const { result, rerender } = show('/api/a', { keep: true });
    await waitFor(() => expect(result.current.data).toBe('mine'));
    load.mockImplementation(() => new Promise(() => {}));
    rerender({ at: '/api/b' });
    await act(async () => { void loadForSomebodyElse(); });
    await waitFor(() => expect(result.current.data).toBeUndefined());
  });

  it('takes a change without asking again', async () => {
    load.mockResolvedValue({ name: 'Elm' });
    const { result } = show('/api/a');
    await waitFor(() => expect(result.current.data).toEqual({ name: 'Elm' }));
    act(() => result.current.change((now) => ({ ...now, name: 'Oak' })));
    await waitFor(() => expect(result.current.data).toEqual({ name: 'Oak' }));
    expect(load).toHaveBeenCalledOnce();
  });

  it('keeps a change when an answer from before it arrives later', async () => {
    const waiting = answersByHand();
    const { result } = show('/api/a');
    await act(async () => waiting['/api/a'].resolve('before'));
    await waitFor(() => expect(result.current.data).toBe('before'));
    act(() => { void result.current.reload(); });
    act(() => result.current.change(() => 'after'));
    await act(async () => waiting['/api/a'].resolve('before'));
    await waitFor(() => expect(result.current).toMatchObject({ data: 'after', asking: false }));
  });
});

describe('what is asked for again as time passes', () => {
  it('is asked while it is on screen, and when the person comes back to the window', async () => {
    vi.useFakeTimers();
    try {
      load.mockResolvedValue([]);
      const { unmount } = show('/api/items', { every: 1000 });
      await act(() => vi.advanceTimersByTimeAsync(2100));
      expect(load).toHaveBeenCalledTimes(3);
      await act(async () => { window.dispatchEvent(new Event('visibilitychange')); await vi.advanceTimersByTimeAsync(10); });
      expect(load).toHaveBeenCalledTimes(4);
      unmount();
      await vi.advanceTimersByTimeAsync(5000);
      expect(load).toHaveBeenCalledTimes(4);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe('refresh', () => {
  async function shown(...addresses) {
    load.mockImplementation(async (address) => address);
    const pages = addresses.map((address) => show(address));
    await waitFor(() => pages.forEach((page, i) => expect(page.result.current.data).toBe(addresses[i])));
    load.mockClear();
  }

  it('asks again for what is below the address, and for nothing beside it', async () => {
    await shown('/api/blog', '/api/blog/posts?q=x', '/api/blog-old', '/api/notices');
    await act(() => refresh('/api/blog'));
    expect(load.mock.calls.flat().sort()).toEqual(['/api/blog', '/api/blog/posts?q=x']);
  });

  it('happens for everything on screen when the assistant has changed something', async () => {
    await shown('/api/blog', '/api/notices');
    await act(async () => refresh());
    expect(load.mock.calls.flat().sort()).toEqual(['/api/blog', '/api/notices']);
  });

  it('does not take a first answer from before the change for the new one', async () => {
    const answers = [];
    load.mockImplementation(() => new Promise((resolve) => { answers.push(resolve); }));
    const { result } = show('/api/speakers');
    let done;
    act(() => { done = refresh('/api/speakers'); });
    await waitFor(() => expect(answers).toHaveLength(2));
    await act(async () => { answers[0]('before'); answers[1]('after'); await done; });
    expect(result.current.data).toBe('after');
  });

  it('is not needed for a form: it never starts from what another part of the page had loaded', async () => {
    load.mockResolvedValueOnce('old').mockResolvedValueOnce('new');
    const page = show('/api/settings');
    await waitFor(() => expect(page.result.current.data).toBe('old'));
    const form = show('/api/settings', { once: true });
    expect(form.result.current.data).toBeUndefined();
    await waitFor(() => expect(form.result.current.data).toBe('new'));
    expect(page.result.current.data).toBe('old');
  });

  it('leaves alone what a form was filled in from, which the next opening asks for anew', async () => {
    load.mockResolvedValueOnce('first').mockResolvedValueOnce('second');
    const form = show('/api/settings', { once: true });
    await waitFor(() => expect(form.result.current.data).toBe('first'));
    await act(() => refresh());
    expect(load).toHaveBeenCalledOnce();
    form.unmount();
    await act(() => new Promise((dropped) => { setTimeout(dropped, 5); }));
    const again = show('/api/settings', { once: true });
    await waitFor(() => expect(again.result.current.data).toBe('second'));
  });
});

describe('a list shown page by page', () => {
  it('goes on where it was, names a row once and says when there is more', async () => {
    const pages = { 0: [{ id: 1 }, { id: 2 }], 2: [{ id: 2, late: true }] };
    load.mockImplementation(async (address) => pages[new URL(address, 'http://x').searchParams.get('offset')]);
    const { result } = renderHook(() => useLoadedPages('/api/log?q=a', fullPages(2), load));
    await waitFor(() => expect(result.current.items).toEqual([{ id: 1 }, { id: 2 }]));
    expect(result.current.hasMore).toBe(true);
    await act(() => result.current.loadMore());
    await waitFor(() => expect(result.current.items).toEqual([{ id: 1 }, { id: 2, late: true }]));
    expect(result.current.hasMore).toBe(false);
    expect(load.mock.calls.flat().filter((a) => typeof a === 'string')).toEqual(['/api/log?q=a&limit=2&offset=0', '/api/log?q=a&limit=2&offset=2']);
  });

  it('keeps the rows, and says so apart, when only the next page fails', async () => {
    load.mockResolvedValueOnce([{ id: 1 }]).mockRejectedValueOnce(new Error('Busy.'));
    const { result } = renderHook(() => useLoadedPages('/api/log', fullPages(1), load));
    await waitFor(() => expect(result.current.hasMore).toBe(true));
    await act(() => result.current.loadMore());
    await waitFor(() => expect(result.current).toMatchObject({ items: [{ id: 1 }], error: '', moreError: 'Busy.' }));
  });

  it('reads an answer that wraps its rows and says itself whether there is more', async () => {
    const shape = { rowsOf: (answer) => answer.posts, moreAfter: (answer) => answer.has_more };
    load.mockResolvedValueOnce({ tags: ['roads'], posts: [{ id: 1 }], has_more: true }).mockResolvedValueOnce({ tags: [], posts: [{ id: 5 }], has_more: false });
    const { result } = renderHook(() => useLoadedPages('/api/feed', shape, load));
    await waitFor(() => expect(result.current.hasMore).toBe(true));
    await act(() => result.current.loadMore());
    await waitFor(() => expect(result.current.items).toEqual([{ id: 1 }, { id: 5 }]));
    expect(result.current.first.tags).toEqual(['roads']);
    expect(load.mock.calls.map(([address]) => address)).toEqual(['/api/feed', '/api/feed?offset=1']);
  });
});

describe('several loads shown as one', () => {
  it('wait for each other, and only what failed is asked again', async () => {
    const good = { loading: false, error: '', reload: vi.fn() };
    const bad = { loading: false, error: 'No answer.', reload: vi.fn() };
    expect(together(good, { ...good, loading: true }).loading).toBe(true);
    const both = together(good, bad);
    expect(both).toMatchObject({ loading: false, error: 'No answer.' });
    await both.reload();
    expect([good.reload.mock.calls.length, bad.reload.mock.calls.length]).toEqual([0, 1]);
  });
});

describe('useSettled', () => {
  it('waits until the typing stops', () => {
    vi.useFakeTimers();
    try {
      const { result, rerender } = renderHook(({ q }) => useSettled(q, 200), { initialProps: { q: '' } });
      rerender({ q: 'e' });
      act(() => vi.advanceTimersByTime(150));
      rerender({ q: 'el' });
      act(() => vi.advanceTimersByTime(150));
      expect(result.current).toBe('');
      act(() => vi.advanceTimersByTime(50));
      expect(result.current).toBe('el');
      rerender({ q: '' });
      expect(result.current).toBe('');
    } finally {
      vi.useRealTimers();
    }
  });
});
