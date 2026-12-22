/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { afterEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import { resolveActionItems } from '../actionItemsUtils.js';

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe('resolveActionItems', () => {
  it('sends batches the API will process in full', async () => {
    const sizes = [];
    vi.stubGlobal('fetch', vi.fn(async (_u, o) => { sizes.push(JSON.parse(o.body).item_keys.length); return jsonResponse({ ok: true }); }));
    await resolveActionItems(Array.from({ length: 230 }, (_, i) => `k:${i}`));
    expect(sizes).toEqual([100, 100, 30]);
  });
});
