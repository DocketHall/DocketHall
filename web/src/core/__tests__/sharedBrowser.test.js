import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import { forgetOtherUsers } from '../session.js';
import { loadSignedInUser } from '../signedIn.js';

const queue = (id) => `dockethall_inspector_queue_cache_v2_${location.host}_${id}`;
const parcels = (id) => `dockethall_inspector_parcels_v2_${location.host}_${id}`;
const drafts = (id) => `dockethall_inspector_drafts_v2_${location.host}_${id}`;
const PREFILL = 'dockethall_permit_prefill';
const kept = () => Object.keys(localStorage).sort();

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  for (const id of [5, 15]) for (const key of [queue(id), parcels(id), drafts(id)]) localStorage.setItem(key, '{}');
});
afterEach(() => vi.unstubAllGlobals());

describe('what earlier users of a browser left behind', () => {
  it('is removed when somebody else is signed in, except inspections not sent yet', () => {
    forgetOtherUsers({ id: 5 });
    expect(kept()).toEqual([queue(5), parcels(5), drafts(5), drafts(15)].sort());
  });

  it('is removed when nobody is signed in any more', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => jsonResponse({ detail: 'Not authenticated' }, 401)));
    expect(await loadSignedInUser()).toBeNull();
    expect(kept()).toEqual([drafts(5), drafts(15)].sort());
  });

  it.each([
    ['cannot be reached', async () => { throw new TypeError('Failed to fetch'); }],
    ['is failing', async () => jsonResponse({}, 502)],
  ])('stays while the server %s, for an inspector without a connection', async (_, answer) => {
    vi.stubGlobal('fetch', vi.fn(answer));
    await expect(loadSignedInUser()).rejects.toThrow();
    expect(kept()).toHaveLength(6);
  });

  it('does not fill in a permit application for the next user of the tab', () => {
    forgetOtherUsers({ id: 5 });
    sessionStorage.setItem(PREFILL, '{"title":"Deck"}');
    forgetOtherUsers({ id: 5 });
    expect(sessionStorage.getItem(PREFILL)).toBeTruthy();
    forgetOtherUsers({ id: 15 });
    expect(sessionStorage.getItem(PREFILL)).toBeNull();
  });
});
