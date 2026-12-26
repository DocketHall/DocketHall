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
import { componentSources } from '../sourceFiles.js';

describe('accessibility rules for component markup', () => {
  it('every component follows the WCAG 2.2 AA markup rules', () => {
    const files = componentSources();
    const emptyTh = [];
    const unlabeledTablists = [];
    const tablistNoRoving = [];
    const hrefHash = [];

    for (const { rel, text } of files) {
      if (/<th\b[^>]*>\s*<\/th>|<th\b[^>]*\/>/.test(text)) emptyTh.push(rel);
      if (/<a\b[^>]*href\s*=\s*["']#["']/.test(text)) hrefHash.push(rel);
      if (text.includes('role="tablist"')) {
        const hasLabel = /role="tablist"[^>]*aria-label|aria-label[^>]*role="tablist"/.test(text);
        if (!hasLabel) unlabeledTablists.push(rel);
      }
      // An attribute follows a space. In a selector, '[role="tab"]', the word follows a bracket.
      if (/\srole="tab"/.test(text) && !text.includes('tabIndex=')) {
        tablistNoRoving.push(rel);
      }
    }

    expect(emptyTh, 'No empty <th> headers').toEqual([]);
    expect(hrefHash, 'No <a href="#"> placeholder links').toEqual([]);
    expect(unlabeledTablists, 'Every role="tablist" has an aria-label').toEqual([]);
    expect(tablistNoRoving, 'Every role="tab" group uses roving tabIndex').toEqual([]);

    const nativeConfirms = [];
    const hiddenFileLabels = [];
    const badRoleMenus = [];
    const dupTableLabels = [];
    const genericTableLabels = [];
    const missingAutoComplete = [];
    const missingNewTabNotice = [];
    const tablistsNoKeyDown = [];
    const togglesNoExpanded = [];
    const labelInNameMismatch = [];
    const malformedTableLabels = [];
    const unlabeledDialogs = [];
    const nestedSummaryControls = [];
    const unwrappedTables = [];
    const genericUploadInputs = [];
    const staticErrorStatusRoles = [];
    const unboundedGridMinmax = [];
    const modalLabelIssues = [];
    for (const { rel, text } of files) {
      if (rel !== 'src/core/ConfirmDialog.tsx' && /\b(?:window\.)?(?:confirm|prompt|alert)\s*\(/.test(text)) {
        nativeConfirms.push(rel);
      }
      if (/<label\b[^>]*>[\s\S]{0,400}?<input\b[^>]*type=["']file["'][^>]*(?:display\s*:\s*['"]none['"]|\bhidden\b)/.test(text)) {
        hiddenFileLabels.push(rel);
      }
      if (/role=["']menu["']/.test(text) && !/role=["']menuitem/.test(text)) {
        badRoleMenus.push(rel);
      }
      const tableLabels = [...text.matchAll(/<table\b[^>]*aria-label="([^"]*)"/g)].map((m) => m[1]);
      if (tableLabels.length !== new Set(tableLabels).size) {
        dupTableLabels.push(rel);
      }
      if (tableLabels.some((lbl) => /\btable$/i.test(lbl.trim()))) {
        genericTableLabels.push(rel);
      }
      for (const m of text.matchAll(/<input\b[^>]*>/gs)) {
        const tag = m[0];
        if (/\btype=["'](?:email|tel|password)["']/.test(tag) && !/\bautoComplete\b/.test(tag)) {
          missingAutoComplete.push(rel);
          break;
        }
      }
      for (const m of text.matchAll(/<a\b[^>]*target=["']_blank["'][^>]*>[\s\S]*?<\/a>/g)) {
        const el = m[0];
        if (!/sr-only|new tab|aria-label/i.test(el)) {
          missingNewTabNotice.push(rel);
          break;
        }
      }
      for (const m of text.matchAll(/<[^>]*role=["']tablist["'][^>]*>/g)) {
        if (!/\bonKeyDown\b/.test(m[0])) {
          tablistsNoKeyDown.push(rel);
          break;
        }
      }
      for (const m of text.matchAll(/<button\b[^>]*>/gs)) {
        const tag = m[0];
        if (/set[A-Z]\w*\(\s*(?:\(?\w+\)?\s*=>\s*!\w+|!\w+)\s*\)/.test(tag) && !/\baria-(?:expanded|pressed)\b/.test(tag)) {
          togglesNoExpanded.push(rel);
          break;
        }
      }
      for (const m of text.matchAll(/<button\b((?:[^>{}]|\{(?:[^{}]|\{[^}]*\})*\})*)>([^<{]+)<\/button>/g)) {
        const ariaMatch = m[1].match(/\baria-label=["']([^"']+)["']/);
        if (!ariaMatch) continue;
        const aria = ariaMatch[1].trim().toLowerCase();
        const vis = m[2].replace(/&[a-z]+;|[←→▾▴×✕•]/g, '').trim().toLowerCase();
        if (vis.length > 1 && !aria.includes(vis)) {
          labelInNameMismatch.push(`${rel} (${vis} vs ${aria})`);
        }
      }
      if (tableLabels.some((lbl) => !lbl.trim() || /\(\s*of\s*\)/i.test(lbl))) {
        malformedTableLabels.push(rel);
      }
      for (const tm of rel.endsWith('core/DataTable.tsx') ? [] : text.matchAll(/<(?:table|DataTable)\b/g)) {
        const before = text.slice(Math.max(0, tm.index - 450), tm.index);
        if (!before.includes('role="region"') || !before.includes('tabIndex={0}')) {
          unwrappedTables.push(rel);
          break;
        }
      }
      if (/aria-label=["']Upload file["']/.test(text)) {
        genericUploadInputs.push(rel);
      }
      for (const dm of text.matchAll(/<dialog\b([^>]*)>/g)) {
        if (!/\baria-label(?:ledby)?\s*=/.test(dm[1])) {
          unlabeledDialogs.push(rel);
        }
      }
      for (const sm of text.matchAll(/<summary\b[^>]*>([\s\S]*?)<\/summary>/g)) {
        if (/<(?:button|input|select|a)\b/.test(sm[1])) {
          nestedSummaryControls.push(rel);
        }
      }
      if (/isError\s*\?\s*['"]error-msg['"]\s*:\s*['"]ok-msg['"][^>]*role="status"/.test(text)) {
        staticErrorStatusRoles.push(rel);
      }
      for (const gm of text.matchAll(/minmax\(\s*(\d+)px\s*,/g)) {
        if (Number(gm[1]) >= 290) {
          unboundedGridMinmax.push(`${rel} (minmax(${gm[1]}px, ...))`);
        }
      }
      for (const mm of text.matchAll(/<ModalDialog\b([\s\S]*?)>/g)) {
        const props = mm[1];
        const hasLabel = /\bariaLabel(?:ledBy)?\s*=/.test(props);
        if (!hasLabel) {
          modalLabelIssues.push(`${rel} (missing ariaLabel/ariaLabelledBy)`);
        } else {
          const idMatch = props.match(/ariaLabelledBy=["']([^"']+)["']/);
          if (idMatch && !text.includes(`id="${idMatch[1]}"`) && !text.includes(`id='${idMatch[1]}'`)) {
            modalLabelIssues.push(`${rel} (missing id="${idMatch[1]}")`);
          }
        }
      }
    }
    expect(nativeConfirms, 'No native confirm/prompt/alert calls outside ConfirmDialog fallback').toEqual([]);
    expect(hiddenFileLabels, 'No keyboard-unreachable display:none/hidden file inputs inside <label> (use className="sr-only")').toEqual([]);
    expect(badRoleMenus, 'No role="menu" containers without role="menuitem" children').toEqual([]);
    expect(dupTableLabels, 'Tables within the same component have distinct aria-labels').toEqual([]);
    expect(genericTableLabels, 'Tables use descriptive aria-labels rather than generic "... table"').toEqual([]);
    expect(missingAutoComplete, 'Email, tel, and password inputs declare autoComplete').toEqual([]);
    expect(missingNewTabNotice, 'External target="_blank" links announce opening in a new tab').toEqual([]);
    expect(tablistsNoKeyDown, 'Every role="tablist" supports keyboard arrow navigation via onKeyDown').toEqual([]);
    expect(togglesNoExpanded, 'Toggle buttons declare aria-expanded or aria-pressed').toEqual([]);
    expect(labelInNameMismatch, 'Button aria-label includes visible button text (WCAG 2.5.3)').toEqual([]);
    expect(malformedTableLabels, 'No empty or malformed "( of )" table aria-labels').toEqual([]);
    expect(unwrappedTables, 'Every <table> is wrapped in a keyboard-focusable role="region" tabIndex={0} scroll container').toEqual([]);
    expect(genericUploadInputs, 'No generic aria-label="Upload file" inputs').toEqual([]);
    expect(unlabeledDialogs, 'Every native <dialog> has aria-label or aria-labelledby').toEqual([]);
    expect(nestedSummaryControls, 'No interactive controls nested inside <summary>').toEqual([]);
    expect(staticErrorStatusRoles, 'Error banners using isError must use role={isError ? "alert" : "status"}').toEqual([]);
    expect(unboundedGridMinmax, 'No minmax(>=290px, ...) without min(100%, ...) (WCAG 1.4.10 Reflow at 320px)').toEqual([]);
    expect(modalLabelIssues, 'Every ModalDialog has a valid ariaLabel or ariaLabelledBy target ID').toEqual([]);

    // Zero native <dialog> tags remaining after ModalDialog migration
    const nativeDialogs = [];
    for (const { rel, text } of files) {
      if (/<dialog\b/.test(text)) {
        nativeDialogs.push(rel);
      }
    }
    expect(nativeDialogs, 'All dialogs migrated to ModalDialog').toEqual([]);
  });

  it('every use of InlineEditable passes a title', () => {
    const missing = componentSources().flatMap(({ rel, text }) => (
      text.split('<InlineEditable').slice(1)
        .filter((block) => !/\btitle=/.test(block.split('/>')[0]))
        .map(() => rel)
    ));
    expect(missing).toEqual([]);
  });
});
