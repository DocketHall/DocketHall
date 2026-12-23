/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { act, renderHook, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply } from '../../../test/fetch.js';
import { useCodeSections } from '../manage/useCodeSections.js';

describe('useCodeSections', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('reports a server fault', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply({}, 500)));
    const { result } = renderHook(() => useCodeSections());
    await waitFor(() => expect(result.current.codeSectionsFailed).toBe(true));
  });

  it('is quiet when the city has turned the code off', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply({}, 404)));
    const { result } = renderHook(() => useCodeSections());
    await act(async () => {});
    expect(result.current).toEqual({ codeSections: [], codeSectionsFailed: false });
  });
});
