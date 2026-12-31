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

import { addAnnouncer } from './announce.js';
import { publicFetch } from './publicFetch.js';
import type { PdfUploadCheckOut } from './apiTypes/index.js';

export function scrollBehavior() {
  if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    return 'auto';
  }
  return 'smooth';
}

const GENERIC_LINK_LABELS = new Set([
  'click here',
  'here',
  'read more',
  'learn more',
  'more',
  'more info',
  'link',
  'this link',
  'website',
  'details',
]);

/**
 * Flag generic link labels ("Click here", "Read more", etc.) so clerks use
 * descriptive WCAG 2.4.4 link text (e.g. "Download 2026 Budget (PDF)").
 */
export function getLinkTextWarnings(text: unknown, { isStandaloneLabel = false } = {}) {
  const raw = String(text || '').trim();
  if (!raw) return [];
  const found = new Set<string>();

  if (isStandaloneLabel) {
    const norm = raw.toLowerCase().replace(/[.!?:]+$/, '').trim();
    if (GENERIC_LINK_LABELS.has(norm)) {
      found.add(raw);
    }
  } else {
    // Match Markdown links [label](url) and HTML <a ...>label</a>
    const mdRe = /\[([^\]]+)\]\([^)]+\)/g;
    let m;
    while ((m = mdRe.exec(raw)) !== null) {
      const norm = m[1].toLowerCase().replace(/[.!?:]+$/, '').trim();
      if (GENERIC_LINK_LABELS.has(norm)) found.add(m[1].trim());
    }
    const htmlRe = /<a\b[^>]*>([^<]+)<\/a>/gi;
    while ((m = htmlRe.exec(raw)) !== null) {
      const norm = m[1].toLowerCase().replace(/[.!?:]+$/, '').trim();
      if (GENERIC_LINK_LABELS.has(norm)) found.add(m[1].trim());
    }
    // Also catch standalone phrases like "click here" in plain text
    if (/\bclick here\b/i.test(raw)) found.add('click here');
  }

  return Array.from(found).map(
    (phrase) => `Avoid generic link text ("${phrase}"). Use descriptive text like "Download the 2026 Budget (PDF)".`,
  );
}

/**
 * Run POST /api/pdf/check on a browser File before/during upload and return
 * user-friendly accessibility warnings (e.g. scanned image PDF without text layer).
 */
export async function checkPdfFileBeforeUpload(file: File | null | undefined) {
  // The server refuses the old Office types outright, so there is nothing to warn about first.
  if (!file || !/\.(pdf|docx|xlsx|pptx)$/i.test(file.name || '')) return null;
  try {
    const fd = new FormData();
    fd.append('file', file);
    return await publicFetch<PdfUploadCheckOut>('/api/pdf/check', { body: fd, saves: false });
  } catch {
    return null;
  }
}

export const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(', ');

const FIELD_SELECTOR = 'input:not([type="button"]):not([type="submit"]), select, textarea';

/** Where a dialog starts: its first field, else its first control after the close button. */
function firstStop(focusables: HTMLElement[]) {
  return focusables.find((el) => el.matches(FIELD_SELECTOR))
    || focusables.find((el) => !el.hasAttribute('data-dialog-close'))
    || focusables[0];
}

const focusableIn = (container: HTMLElement) => Array.from(container.querySelectorAll(FOCUSABLE_SELECTOR)).filter(
  (el): el is HTMLElement => el instanceof HTMLElement && el.offsetParent !== null && !el.hasAttribute('hidden'),
);

/** Move the focus into a dialog, unless it is there. */
function focusWithin(container: HTMLElement) {
  if (container.contains(document.activeElement)) return;
  const focusables = focusableIn(container);
  if (focusables.length > 0) {
    firstStop(focusables).focus();
  } else {
    if (!container.hasAttribute('tabindex')) container.setAttribute('tabindex', '-1');
    container.focus();
  }
}

/**
 * Attach WCAG 2.1/2.2 modal dialog keyboard behavior (focus entry, Tab trapping,
 * Escape-to-close, and focus restoration on unmount/close) to a dialog container.
 * Returns a cleanup function suitable for React useEffect.
 */
const _dialogStack: { container: HTMLElement; onClose?: () => void }[] = [];

export function attachDialogA11y(container: HTMLElement | null | undefined, onClose?: () => void) {
  if (!container) return () => {};
  const previouslyFocused = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  const entry = { container, onClose };
  _dialogStack.push(entry);
  addAnnouncer(container);

  focusWithin(container);

  const handleKeyDown = (e: KeyboardEvent) => {
    if (_dialogStack[_dialogStack.length - 1] !== entry) return;
    if (e.key === 'Escape') {
      // An open popover inside the dialog handles Escape itself.
      if (container.querySelector('[data-escape-layer]')) return;
      if (typeof onClose === 'function') {
        e.preventDefault();
        e.stopPropagation();
        e.stopImmediatePropagation?.();
        onClose();
      }
      return;
    }
    if (e.key !== 'Tab') return;
    const focusables = focusableIn(container);
    if (focusables.length === 0) {
      e.preventDefault();
      return;
    }
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (e.shiftKey) {
      if (document.activeElement === first || !container.contains(document.activeElement)) {
        e.preventDefault();
        last.focus();
      }
    } else if (document.activeElement === last || !container.contains(document.activeElement)) {
      e.preventDefault();
      first.focus();
    }
  };

  document.addEventListener('keydown', handleKeyDown, true);
  return () => {
    const idx = _dialogStack.lastIndexOf(entry);
    if (idx !== -1) _dialogStack.splice(idx, 1);
    document.removeEventListener('keydown', handleKeyDown, true);
    if (previouslyFocused?.isConnected && previouslyFocused !== document.body) previouslyFocused.focus();
    // Pressing on plain text puts the focus nowhere. The dialog under this one still needs it.
    else if (_dialogStack.length) focusWithin(_dialogStack[_dialogStack.length - 1].container);
  };
}

/**
 * Keyboard navigation handler for WAI-ARIA tablist containers (ArrowLeft,
 * ArrowRight, Home, End) with automatic activation.
 */
export function handleTabListKeyDown(e: { key: string; currentTarget: Element | null; preventDefault: () => void }) {
  if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(e.key)) return;
  const tablist = e.currentTarget;
  if (!tablist) return;
  const tabs = Array.from(tablist.querySelectorAll<HTMLElement>('[role="tab"]:not([disabled])'));
  if (tabs.length === 0) return;
  const currentIdx = tabs.findIndex((tab) => tab === document.activeElement);
  if (currentIdx === -1) return;
  e.preventDefault();
  let nextIdx = currentIdx;
  if (e.key === 'ArrowRight') nextIdx = (currentIdx + 1) % tabs.length;
  else if (e.key === 'ArrowLeft') nextIdx = (currentIdx - 1 + tabs.length) % tabs.length;
  else if (e.key === 'Home') nextIdx = 0;
  else if (e.key === 'End') nextIdx = tabs.length - 1;
  tabs[nextIdx].focus();
  tabs[nextIdx].click();
}


/** Attributes for one tab button; `tab` is the selected id (WAI-ARIA tabs pattern). */
export const tabAttrs = (prefix: string, id: string | number, tab: string | number) => ({
  id: `${prefix}-tab-${id}`,
  'aria-controls': id === tab ? `${prefix}-tabpanel` : undefined,
});

/** Attributes for the single panel that shows the selected tab's content. */
export const tabPanelAttrs = (prefix: string, tab: string | number) => ({
  id: `${prefix}-tabpanel`,
  role: 'tabpanel',
  'aria-labelledby': `${prefix}-tab-${tab}`,
});
