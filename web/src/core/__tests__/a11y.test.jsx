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

import React, { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { handleTabListKeyDown } from '../a11y.js';
import AccountMenu from '../AccountMenu.jsx';
import Breadcrumb from '../Breadcrumb.jsx';
import CivicAppLauncher from '../CivicAppLauncher.jsx';
import { confirmAction, useConfirmDialog } from '../ConfirmDialog.jsx';
import EmptyState from '../EmptyState.jsx';
import LoadingSkeleton from '../LoadingSkeleton.jsx';
import ModalDialog from '../ModalDialog.jsx';
import PublicAiAssistant from '../PublicAiAssistant.jsx';
import StatusBadge from '../StatusBadge.jsx';
import TermTip from '../TermTip.jsx';
import { DEFAULT_THEME, THEME_PRESETS, getThemeContrastWarnings } from '../theme.js';
import { ToastProvider, useToast } from '../toast.jsx';
import { GlobalSearchBar } from '../../public/PublicHomeWidgets.jsx';

function ModalHarness() {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>Open Modal</button>
      {open && (
        <ModalDialog ariaLabelledBy="harness-title" onClose={() => setOpen(false)}>
          <h2 id="harness-title">Test Dialog</h2>
          <button type="button">First Action</button>
          <button type="button" onClick={() => setOpen(false)}>Close</button>
        </ModalDialog>
      )}
    </div>
  );
}

function ToastHarness() {
  const showToast = useToast();
  return (
    <div>
      <button type="button" onClick={() => showToast('Saved cleanly', 'ok')}>Trigger Ok</button>
      <button type="button" onClick={() => showToast('Request failed', 'error')}>Trigger Error</button>
    </div>
  );
}

function ConfirmHarness({ onResult }) {
  const { askConfirm, confirmDialog } = useConfirmDialog();
  return (
    <div>
      <button
        type="button"
        onClick={async () => {
          const val = await askConfirm({
            title: 'Save as Template',
            promptLabel: 'Template name',
            promptDefault: 'Council Template',
            confirmLabel: 'Save Template',
          });
          onResult(val);
        }}
      >
        Open Prompt
      </button>
      {confirmDialog}
    </div>
  );
}

describe('Accessibility helpers and widgets', () => {
  it('ModalDialog closes on Escape and restores focus to trigger', async () => {
    render(<ModalHarness />);
    const trigger = screen.getByRole('button', { name: 'Open Modal' });
    trigger.focus();
    fireEvent.click(trigger);

    const dialog = screen.getByRole('dialog', { name: 'Test Dialog' });
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveAttribute('aria-modal', 'true');

    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
    expect(document.activeElement).toBe(trigger);
  });

  it('PublicAiAssistant drawer exposes dialog role, labeled input, and Escape dismissal', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ enabled: true, configured: true }),
    });
    vi.stubGlobal('fetch', fetchMock);

    render(<PublicAiAssistant activeTab="home" />);
    const launcher = await screen.findByTestId('public-ai-launcher');
    expect(launcher).toHaveAttribute('aria-haspopup', 'dialog');

    launcher.focus();
    fireEvent.click(launcher);

    const panel = await screen.findByTestId('public-ai-panel');
    expect(panel).toHaveAttribute('role', 'dialog');
    expect(panel).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByLabelText('Ask a question about city services')).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => {
      expect(screen.queryByTestId('public-ai-panel')).not.toBeInTheDocument();
    });

    vi.unstubAllGlobals();
  });

  it('GlobalSearchBar keeps Search button enabled and announces short-query hint', () => {
    render(<GlobalSearchBar heroMode onSelectTab={() => {}} />);
    const searchBtn = screen.getByRole('button', { name: /Search/i });
    expect(searchBtn).not.toBeDisabled();

    fireEvent.click(searchBtn);
    expect(screen.getByRole('status')).toHaveTextContent(/at least 2 characters/i);
  });

  it('handleTabListKeyDown supports ArrowRight, ArrowLeft, Home, and End navigation', () => {
    render(
      <div role="tablist" aria-label="Test tabs" onKeyDown={handleTabListKeyDown}>
        <button type="button" role="tab" aria-selected="true">Tab 1</button>
        <button type="button" role="tab" aria-selected="false">Tab 2</button>
        <button type="button" role="tab" aria-selected="false">Tab 3</button>
      </div>,
    );
    const tabs = screen.getAllByRole('tab');
    tabs[0].focus();
    fireEvent.keyDown(tabs[0], { key: 'ArrowRight' });
    expect(document.activeElement).toBe(tabs[1]);

    fireEvent.keyDown(tabs[1], { key: 'End' });
    expect(document.activeElement).toBe(tabs[2]);

    fireEvent.keyDown(tabs[2], { key: 'ArrowRight' });
    expect(document.activeElement).toBe(tabs[0]);

    fireEvent.keyDown(tabs[0], { key: 'ArrowLeft' });
    expect(document.activeElement).toBe(tabs[2]);

    fireEvent.keyDown(tabs[2], { key: 'Home' });
    expect(document.activeElement).toBe(tabs[0]);
  });

  it('ToastProvider exposes assertive alert for errors, polite status for ok, and explicit dismiss', () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Trigger Ok' }));
    expect(screen.getByRole('status')).toHaveTextContent('Saved cleanly');

    fireEvent.click(screen.getByRole('button', { name: 'Trigger Error' }));
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Request failed');

    const dismissButtons = screen.getAllByRole('button', { name: 'Dismiss notification' });
    fireEvent.click(dismissButtons[0]);
    expect(screen.queryByText('Saved cleanly')).not.toBeInTheDocument();
  });

  it('TermTip links tooltip via aria-describedby and preserves visible label text', () => {
    render(<TermTip term="Quorum" tip="Minimum number of voting members required to conduct business." />);
    const btn = screen.getByRole('button', { name: 'Quorum' });
    expect(btn).not.toHaveAttribute('aria-describedby');

    fireEvent.click(btn);
    const tooltip = screen.getByRole('tooltip');
    expect(tooltip).toHaveTextContent(/Minimum number of voting members/i);
    expect(btn).toHaveAttribute('aria-describedby', tooltip.id);
  });

  it('useConfirmDialog renders accessible prompt modal and resolves submitted value', async () => {
    const onResult = vi.fn();
    render(<ConfirmHarness onResult={onResult} />);

    fireEvent.click(screen.getByRole('button', { name: 'Open Prompt' }));
    expect(screen.getByRole('dialog', { name: 'Save as Template' })).toBeInTheDocument();

    const input = screen.getByLabelText('Template name');
    fireEvent.change(input, { target: { value: 'Regular Meeting Template' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Template' }));

    await waitFor(() => {
      expect(onResult).toHaveBeenCalledWith('Regular Meeting Template');
    });
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('confirmAction renders accessible modal via ConfirmDialogHost inside ToastProvider', async () => {
    render(
      <ToastProvider>
        <div>App content</div>
      </ToastProvider>,
    );
    let pending;
    act(() => {
      pending = confirmAction('Delete item "Test"?');
    });
    const dialog = await screen.findByRole('dialog', { name: 'Delete item "Test"?' });
    expect(dialog).toHaveTextContent('This cannot be undone.');
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument();
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await expect(pending).resolves.toBe(false);
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });
  });

  it('DEFAULT_THEME and all THEME_PRESETS pass WCAG 2.2 AA contrast checks', () => {
    expect(getThemeContrastWarnings(DEFAULT_THEME)).toEqual([]);
    for (const preset of THEME_PRESETS) {
      expect(
        getThemeContrastWarnings(preset),
        `Contrast warnings for preset ${preset.name}`,
      ).toEqual([]);
    }
  });

  it('WCAG 2.2 AA static invariants hold across web/src and web/app.css', async () => {
    const fs = await import('node:fs');
    const path = await import('node:path');
    const webRoot = path.resolve(process.cwd());
    const srcRoot = path.join(webRoot, 'src');

    const jsxFiles = [];
    const walk = (dir) => {
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        if (entry.name === '__tests__') continue;
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) walk(full);
        else if (/\.(jsx|tsx)$/.test(entry.name)) jsxFiles.push(full);
      }
    };
    walk(srcRoot);

    const emptyTh = [];
    const unlabeledTablists = [];
    const tablistNoRoving = [];
    const hrefHash = [];

    for (const fp of jsxFiles) {
      const rel = path.relative(webRoot, fp);
      const text = fs.readFileSync(fp, 'utf8');
      if (/<th\b[^>]*>\s*<\/th>|<th\b[^>]*\/>/.test(text)) emptyTh.push(rel);
      if (/<a\b[^>]*href\s*=\s*["']#["']/.test(text)) hrefHash.push(rel);
      if (text.includes('role="tablist"')) {
        const hasLabel = /role="tablist"[^>]*aria-label|aria-label[^>]*role="tablist"/.test(text);
        if (!hasLabel) unlabeledTablists.push(rel);
      }
      if (text.includes('role="tab"') && !text.includes('tabIndex=')) {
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
    for (const fp of jsxFiles) {
      const rel = path.relative(webRoot, fp);
      const text = fs.readFileSync(fp, 'utf8');
      if (rel !== 'src/core/ConfirmDialog.jsx' && /\b(?:window\.)?(?:confirm|prompt|alert)\s*\(/.test(text)) {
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
      for (const tm of rel.endsWith('core/DataTable.jsx') ? [] : text.matchAll(/<(?:table|DataTable)\b/g)) {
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

    const css = fs.readFileSync(path.join(webRoot, 'app.css'), 'utf8');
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

    // Zero native <dialog> tags remaining after ModalDialog migration
    const nativeDialogs = [];
    for (const file of jsxFiles) {
      const text = fs.readFileSync(file, 'utf8');
      if (/<dialog\b/.test(text)) {
        nativeDialogs.push(path.relative(webRoot, file));
      }
    }
    expect(nativeDialogs, 'All dialogs migrated to ModalDialog').toEqual([]);

    const toastBlock = css.match(/\.toast-container\s*\{([^}]*)\}/);
    expect(toastBlock, '.toast-container rule exists in app.css').not.toBeNull();
    const bottomMatch = toastBlock[1].match(/bottom\s*:\s*([\d.]+)rem/);
    const zIndexMatch = toastBlock[1].match(/z-index\s*:\s*(\d+)/);
    expect(Number(bottomMatch?.[1] || 0), '.toast-container clears floating Ask City Hall button').toBeGreaterThanOrEqual(4);
    expect(Number(zIndexMatch?.[1] || 0), '.toast-container stacks above Ask City Hall (z-index 950)').toBeGreaterThan(950);

    const { default: permitsModule } = await import('../../modules/permits/index.jsx');
    const applyRoute = permitsModule.routes.find((r) => r.match('permits-apply'));
    expect(applyRoute?.match('permits-apply')).toEqual({ initialTypeId: null, initialUseId: null });
    expect(applyRoute?.match('permit-apply?type=2&use=5')).toEqual({ initialTypeId: 2, initialUseId: 5 });
  });

  it('CivicAppLauncher opens 9-dots dialog, highlights current route, closes on Escape, and restores focus', () => {
    render(<CivicAppLauncher activeId="permits" />);
    const trigger = screen.getByRole('button', { name: 'City services and apps' });
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
    trigger.focus();
    fireEvent.click(trigger);

    expect(trigger).toHaveAttribute('aria-expanded', 'true');
    const dialog = screen.getByRole('dialog', { name: 'City services and apps' });
    expect(dialog).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Permits' })).toHaveAttribute('aria-current', 'page');

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'City services and apps' })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(trigger);
  });

  it('AccountMenu opens popover, shows user info, closes on Escape, and restores focus', () => {
    const onSignOut = vi.fn();
    render(<AccountMenu me={{ username: 'clerk1', full_name: 'Jane Clerk', role: 'admin' }} onSignOut={onSignOut} />);
    const trigger = screen.getByRole('button', { name: 'clerk1 (Account menu)' });
    trigger.focus();
    fireEvent.click(trigger);

    expect(screen.getByRole('dialog', { name: 'Account menu' })).toBeInTheDocument();
    expect(screen.getByText('Jane Clerk')).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Account menu' })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(trigger);
  });

  it('Shared UI primitives render accessible semantics', () => {
    render(
      <div>
        <StatusBadge status="under_review" />
        <Breadcrumb items={[{ label: 'Home', href: '/' }, { label: 'Permits' }]} />
        <LoadingSkeleton variant="table" label="Loading permits" />
        <EmptyState title="No items" description="Try changing filters." />
      </div>,
    );
    expect(screen.getByText('Under Review')).toHaveClass('badge', 'info');
    expect(screen.getByRole('navigation', { name: 'Breadcrumb' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Loading permits');
    expect(screen.getByText('No items')).toBeInTheDocument();
  });
});
