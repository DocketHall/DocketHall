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

import { publicRequest } from './publicRequest.js';
import type { BrandingPayload, JsonAnswer } from './types.js';
import { setCityZone } from './cityTime.js';
import { setUploadKinds } from './uploadKinds.js';

type Theme = Partial<Pick<BrandingPayload, 'city_timezone_effective' | 'upload_kinds'>> & Pick<BrandingPayload,
  'theme_primary' | 'theme_secondary' | 'theme_tint' | 'theme_bg' | 'theme_surface' | 'theme_header_bg' | 'theme_footer_bg'>;

export const DEFAULT_THEME = {
  theme_primary: '#1d4ed8',
  theme_secondary: '#1d4ed8',
  theme_tint: '#e6f0ff',
  theme_bg: '#f3f5f8',
  theme_surface: '#ffffff',
  theme_header_bg: '#ffffff',
  // Blank: a dark shade of the primary color.
  theme_footer_bg: '',
};

export const THEME_PRESETS = [
  {
    id: 'default',
    label: 'DocketHall Blue (Default)',
    colors: { ...DEFAULT_THEME },
  },
  {
    id: 'dockethall-navy',
    label: 'DocketHall Navy & Sage',
    colors: {
      theme_primary: '#1e3a5f',
      theme_secondary: '#1d4ed8',
      theme_tint: '#e6f0ff',
      theme_bg: '#f3f5f8',
      theme_surface: '#ffffff',
      theme_header_bg: '#ffffff',
      theme_footer_bg: '',
    },
  },
  {
    id: 'forest',
    label: 'Woodland Forest',
    colors: {
      theme_primary: '#2d4a2d',
      theme_secondary: '#3a6647',
      theme_tint: '#e8f0e8',
      theme_bg: '#f4f7f4',
      theme_surface: '#ffffff',
      theme_header_bg: '#ffffff',
      theme_footer_bg: '',
    },
  },
];

function isDarkHex(hex: string) {
  const lum = relativeLuminance(hex);
  return lum !== null && lum < 0.179;
}

function relativeLuminance(hex: string | null | undefined) {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec((hex || '').trim());
  if (!m) return null;
  const toLin = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * toLin(parseInt(m[1], 16))
    + 0.7152 * toLin(parseInt(m[2], 16))
    + 0.0722 * toLin(parseInt(m[3], 16));
}

export function contrastRatio(hexA: string | null | undefined, hexB: string | null | undefined) {
  const l1 = relativeLuminance(hexA);
  const l2 = relativeLuminance(hexB);
  if (l1 === null || l2 === null) return null;
  const [hi, lo] = l1 >= l2 ? [l1, l2] : [l2, l1];
  return (hi + 0.05) / (lo + 0.05);
}

export function getThemeContrastWarnings(theme: Theme = {}) {
  const primary = theme.theme_primary || DEFAULT_THEME.theme_primary;
  const secondary = theme.theme_secondary || DEFAULT_THEME.theme_secondary;
  const tint = theme.theme_tint || DEFAULT_THEME.theme_tint;
  const bg = theme.theme_bg || DEFAULT_THEME.theme_bg;
  const surface = theme.theme_surface || DEFAULT_THEME.theme_surface;
  const headerBg = theme.theme_header_bg || DEFAULT_THEME.theme_header_bg;

  const checks = [
    { a: primary, b: '#ffffff', min: 4.5, desc: `Primary Accent (${primary}) with white button text` },
    { a: primary, b: surface, min: 4.5, desc: `Primary Accent (${primary}) links on Card Surface (${surface})` },
    { a: primary, b: tint, min: 4.5, desc: `Primary Accent (${primary}) text on Soft Highlight (${tint})` },
    { a: primary, b: bg, min: 4.5, desc: `Primary Accent (${primary}) links on Page Background (${bg})` },
    { a: secondary, b: '#ffffff', min: 4.5, desc: `Secondary Accent (${secondary}) with white text (skip link)` },
    { a: secondary, b: tint, min: 4.5, desc: `Secondary Accent (${secondary}) hover text on Soft Highlight (${tint})` },
    { a: secondary, b: surface, min: 3.0, desc: `Secondary Accent (${secondary}) focus/border on Card Surface (${surface})` },
    { a: '#1f2933', b: surface, min: 4.5, desc: `Body text (#1f2933) on Card Surface (${surface})` },
    { a: '#616e7c', b: surface, min: 4.5, desc: `Muted text (#616e7c) on Card Surface (${surface})` },
    { a: '#1f2933', b: bg, min: 4.5, desc: `Body text (#1f2933) on Page Background (${bg})` },
    {
      a: isDarkHex(headerBg) ? '#ffffff' : '#18181c',
      b: headerBg,
      min: 4.5,
      desc: `Header text on Header Background (${headerBg})`,
    },
    {
      a: isDarkHex(headerBg) ? '#e2e8f0' : '#52606d',
      b: headerBg,
      min: 4.5,
      desc: `Header muted text on Header Background (${headerBg})`,
    },
    {
      a: isDarkHex(headerBg) ? '#93c5fd' : secondary,
      b: headerBg,
      min: 3.0,
      desc: `Header focus ring on Header Background (${headerBg})`,
    },
  ];

  const warnings: string[] = [];
  for (const c of checks) {
    const ratio = contrastRatio(c.a, c.b);
    if (ratio !== null && ratio < c.min) {
      warnings.push(`${c.desc}: ${ratio.toFixed(2)}:1 (WCAG 2.1 AA requires >= ${c.min}:1)`);
    }
  }
  return warnings;
}

/**
 * A shade of an accent that reaches 4.5:1 with white text on it and as text on each light
 * background. The colour itself when it already does, or when no darker shade can.
 */
function readableAccent(color: string, backgrounds: string[]) {
  const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(color || '').trim());
  if (!m) return color;
  const full = m[1].length === 3 ? [...m[1]].map((c) => c + c).join('') : m[1];
  const rgb = [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16));
  const against = ['#ffffff', ...backgrounds];
  for (let keep = 100; keep > 0; keep -= 2) {
    const hex = `#${rgb.map((c) => Math.round((c * keep) / 100).toString(16).padStart(2, '0')).join('')}`;
    if (against.every((bg) => (contrastRatio(hex, bg) ?? 21) >= 4.5)) return keep === 100 ? color : hex;
  }
  return color;
}

/** The footer color a city chose, or a dark shade of its primary color when it chose none. */
export function footerColor(theme: Theme = {}) {
  const chosen = sanitizeHexColor(theme.theme_footer_bg, '');
  if (chosen) return chosen;
  let shade = sanitizeHexColor(theme.theme_primary, DEFAULT_THEME.theme_primary);
  if (shade.length === 4) shade = `#${[...shade.slice(1)].map((c) => c + c).join('')}`;
  const rgb = [1, 3, 5].map((i) => parseInt(shade.slice(i, i + 2), 16));
  for (let keep = 100; keep > 0; keep -= 2) {
    const hex = `#${rgb.map((c) => Math.round((c * keep) / 100).toString(16).padStart(2, '0')).join('')}`;
    if (contrastRatio(hex, '#ffffff')! >= 9.5) return hex;  // both are colors, so there is a ratio
  }
  return shade;
}

export function sanitizeHexColor(raw: unknown, fallback: string): string {
  const s = String(raw || '').trim();
  return /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i.test(s) ? s : fallback;
}

/** Use the city's settings on this page: its colours, its time zone and the files that it takes. */
export function applyTheme(theme: Theme = {}) {
  if (typeof document === 'undefined') return;
  setCityZone(theme.city_timezone_effective);
  setUploadKinds(theme.upload_kinds);
  const root = document.documentElement.style;
  const tint = sanitizeHexColor(theme.theme_tint, DEFAULT_THEME.theme_tint);
  const bg = sanitizeHexColor(theme.theme_bg, DEFAULT_THEME.theme_bg);
  const surface = sanitizeHexColor(theme.theme_surface, DEFAULT_THEME.theme_surface);
  const headerBg = sanitizeHexColor(theme.theme_header_bg, DEFAULT_THEME.theme_header_bg);
  const darkHeader = isDarkHex(headerBg);
  // Light brand colours are darkened so that buttons and links stay readable (WCAG 1.4.3).
  const accent = (safe: string) => readableAccent(safe, [surface, bg, tint]);
  const primary = accent(sanitizeHexColor(theme.theme_primary, DEFAULT_THEME.theme_primary));
  const secondary = accent(sanitizeHexColor(theme.theme_secondary, DEFAULT_THEME.theme_secondary));

  root.setProperty('--cd-primary', primary);
  root.setProperty('--cd-secondary', secondary);
  root.setProperty('--cd-tint', tint);
  root.setProperty('--cd-bg', bg);
  root.setProperty('--cd-surface', surface);
  root.setProperty('--cd-header-bg', headerBg);
  root.setProperty('--cd-header-text', darkHeader ? '#ffffff' : '#18181c');
  root.setProperty('--cd-header-muted', darkHeader ? 'rgba(255, 255, 255, 0.85)' : '#52606d');
  root.setProperty('--cd-header-focus', darkHeader ? '#93c5fd' : secondary);
  const footerBg = footerColor(theme);
  root.setProperty('--cd-footer-bg', footerBg);
  // White or black, whichever a chosen colour can carry at 4.5:1.
  root.setProperty('--cd-footer-text', (contrastRatio(footerBg, '#ffffff') ?? 21) >= 4.5 ? '#ffffff' : '#000000');
  root.setProperty('--cd-border', `color-mix(in srgb, ${secondary} 28%, #d9e2ec)`);
}

function brandingCacheKey() {
  if (typeof location === 'undefined') return 'dockethall.branding';
  return `dockethall.branding:${location.origin}`;
}

export function loadCachedBranding() {
  const fallback = { city_title: '', has_city_logo: false };
  try {
    if (typeof localStorage === 'undefined') return fallback;
    const raw = localStorage.getItem(brandingCacheKey());
    if (!raw) return fallback;
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === 'object') {
      applyTheme(parsed);
      return parsed;
    }
  } catch {
    // ignore storage/parse errors
  }
  return fallback;
}

export function fetchBrandingWithRetry(onSuccess: (branding: JsonAnswer) => unknown, { delays = [400, 1000, 2000, 4000] } = {}) {
  let cancelled = false;
  let timerId: ReturnType<typeof setTimeout> | null = null;

  const attempt = (idx: number) => {
    publicRequest('/api/branding', { cache: 'no-store' })
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((b) => {
        if (cancelled || !b || typeof b !== 'object') return;
        try {
          if (typeof localStorage !== 'undefined') {
            localStorage.setItem(brandingCacheKey(), JSON.stringify(b));
          }
        } catch {
          // ignore storage quota errors
        }
        applyTheme(b);
        onSuccess(b);
      })
      .catch(() => {
        if (cancelled || idx >= delays.length) return;
        timerId = setTimeout(() => attempt(idx + 1), delays[idx]);
      });
  };

  attempt(0);
  return () => {
    cancelled = true;
    if (timerId !== null) clearTimeout(timerId);
  };
}
