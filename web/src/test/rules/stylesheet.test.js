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

import { describe, expect, it } from 'vitest';
import { readWebFile } from '../sourceFiles.js';

describe('accessibility rules for app.css', () => {
  it('keeps focus, motion, contrast and stacking rules', () => {
    const css = readWebFile('app.css');
    expect(css).toContain('prefers-reduced-motion');
    expect(css).toContain('forced-colors: active');
    expect(css).toContain('scroll-padding-top');
    expect(css).toContain('.badge.neutral');
    expect(css).toContain('.badge.final');
    expect(css).toContain('.badge.review');
    expect(css).toContain('--cd-border-interactive');
    expect(css).not.toMatch(/outline\s*:\s*none\b/i);
    expect((css.match(/\.empty-state\s*\{/g) || []).length, 'Single .empty-state definition').toBe(1);
    expect((css.match(/\.badge\.draft\s*\{/g) || []).length, 'Single .badge.draft definition').toBe(1);

    const toastBlock = css.match(/\.toast-container\s*\{([^}]*)\}/);
    expect(toastBlock, '.toast-container rule exists in app.css').not.toBeNull();
    const bottomMatch = toastBlock[1].match(/bottom\s*:\s*([\d.]+)rem/);
    const zIndexMatch = toastBlock[1].match(/z-index\s*:\s*(\d+)/);
    expect(Number(bottomMatch?.[1] || 0), '.toast-container clears floating Ask City Hall button').toBeGreaterThanOrEqual(4);
    expect(Number(zIndexMatch?.[1] || 0), '.toast-container stacks above Ask City Hall (z-index 950)').toBeGreaterThan(950);
  });

  it('keeps the text of phone header buttons for assistive technology', () => {
    const css = readWebFile('app.css');
    expect(css).toMatch(/header \.hdr-label[^{]*\{[^}]*clip-path: inset\(50%\)/);
    expect(css).not.toMatch(/\.hdr-label[^{]*\{[^}]*display: none/);
  });
});
