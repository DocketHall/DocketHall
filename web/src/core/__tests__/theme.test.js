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

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { applyTheme, contrastRatio, DEFAULT_THEME, fetchBrandingWithRetry, getThemeContrastWarnings, loadCachedBranding, THEME_PRESETS } from '../theme.js';

describe('branding cache and retry helpers', () => {
  beforeEach(() => {
    const store = new Map();
    vi.stubGlobal('localStorage', {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, String(v)),
      removeItem: (k) => store.delete(k),
    });
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('retries failed /api/branding requests and caches successful response', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, status: 503 })
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({ city_title: 'City of Oakridge', theme_primary: '#2d4a2d' }),
      });
    vi.stubGlobal('fetch', fetchMock);

    const onSuccess = vi.fn();
    const cancel = fetchBrandingWithRetry(onSuccess, { delays: [100, 200] });

    await vi.advanceTimersByTimeAsync(0);
    expect(onSuccess).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(100);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(onSuccess).toHaveBeenCalledWith({ city_title: 'City of Oakridge', theme_primary: '#2d4a2d' });
    expect(loadCachedBranding().city_title).toBe('City of Oakridge');
    cancel();
  });
});

describe('built-in themes', () => {
  it('DEFAULT_THEME and all THEME_PRESETS pass WCAG 2.2 AA contrast checks', () => {
    expect(getThemeContrastWarnings(DEFAULT_THEME)).toEqual([]);
    for (const preset of THEME_PRESETS) {
      expect(
        getThemeContrastWarnings(preset),
        `Contrast warnings for preset ${preset.name}`,
      ).toEqual([]);
    }
  });
});

describe('brand colours', () => {
  const style = () => document.documentElement.style;

  it.each(['#f5b301', '#1d4ed8', '#00a37a', '#ffff00', '#0b1f3a'])('keeps buttons and links readable for %s', (color) => {
    applyTheme({ theme_primary: color, theme_secondary: color });
    for (const name of ['--cd-primary', '--cd-secondary']) {
      for (const bg of ['#ffffff', '#f3f5f8', '#e6f0ff']) {
        expect(contrastRatio(style().getPropertyValue(name), bg)).toBeGreaterThanOrEqual(4.5);
      }
    }
    applyTheme({});
  });

  it('warns about secondary on tint and white text on secondary', () => {
    const warnings = getThemeContrastWarnings({ theme_secondary: '#2563eb', theme_tint: '#e6f0ff' }).join('\n');
    expect(warnings).toMatch(/hover text on Soft Highlight/);
    expect(getThemeContrastWarnings({ theme_secondary: '#f5b301' }).join('\n')).toMatch(/skip link/);
  });
});
