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

  it('lists subsections after their section, told apart from it', async () => {
    const section = (id, section_number, title, children = []) => ({ id, section_number, title, summary: '', children });
    const nested = section(2, '4-1.1', 'Height', [section(3, '(a)', 'Front yards')]);
    vi.stubGlobal('fetch', vi.fn(async () => reply({
      chapters: [{ sections: [section(1, '4-1', 'Fences', [nested]), section(4, '4-2', 'Signs')] }],
    })));
    const { result } = renderHook(() => useCodeSections());
    await waitFor(() => expect(result.current.codeSections).toHaveLength(4));
    expect(result.current.codeSections.map((s) => [s.id, s.optionLabel.trim()])).toEqual([
      [1, '§ 4-1 — Fences'],
      [2, '§ 4-1.1 — Height (under § 4-1)'],
      [3, '§ 4-1.1(a) — Front yards (under § 4-1.1)'],
      [4, '§ 4-2 — Signs'],
    ]);
    expect(result.current.codeSections[2].label).toBe('§ 4-1.1(a) — Front yards');
  });

  it('is quiet when the city has turned the code off', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply({}, 404)));
    const { result } = renderHook(() => useCodeSections());
    await act(async () => {});
    expect(result.current).toEqual({ codeSections: [], codeSectionsFailed: false });
  });
});
