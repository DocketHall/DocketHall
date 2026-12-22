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

/**
 * Protects half-filled forms. Every field the user edits inside the workspace's <main>
 * is compared with the value it had when they first focused it, so no page has to opt in.
 *
 * A successful save clears the fields it covered: api.js calls markSaved() after every
 * accepted write, and the last form or button used decides which fields those were.
 * Add data-no-unsaved to a control (or a wrapper) that is never worth a warning.
 */
import { confirmAction } from './ConfirmDialog.jsx';

const baselines = new Map();
let saveScope = null;
let lastUrl = '';
let bypass = false;

const FILTER_NAME = /^\s*(search|filter|find|jump)\b/i;
const TEXT_TYPES = new Set(['text', 'email', 'tel', 'url', 'number', 'password', '']);

function fieldOf(target) {
  return target?.closest?.('input, textarea, select, [contenteditable="true"]') || null;
}

function isTracked(el) {
  if (!el || !el.closest('main') || el.closest('[data-no-unsaved], [role="search"]')) return false;
  if (el.type === 'search' || el.type === 'hidden') return false;
  const name = `${el.getAttribute('aria-label') || ''}`;
  if (FILTER_NAME.test(name) || FILTER_NAME.test(el.getAttribute('placeholder') || '')) return false;
  if (el.closest('form')) return true;
  // Outside a form, dropdowns, checkboxes and dates are usually list filters.
  return el.tagName === 'TEXTAREA' || el.isContentEditable || el.hasAttribute('contenteditable')
    || (el.tagName === 'INPUT' && TEXT_TYPES.has(el.getAttribute('type') || ''));
}

function valueOf(el) {
  if (el.type === 'checkbox' || el.type === 'radio') return el.checked;
  if (el.type === 'file') return el.files?.length || 0;
  return 'value' in el ? el.value : el.innerHTML;
}

function onFocusIn(e) {
  const el = fieldOf(e.target);
  if (isTracked(el) && !baselines.has(el)) baselines.set(el, { value: valueOf(el), edited: false });
}

function onEdit(e) {
  const el = fieldOf(e.target);
  if (!isTracked(el)) return;
  const known = baselines.get(el);
  if (known) {
    known.edited = true;
  } else {
    // Safari does not focus a checkbox on click, so there is no earlier value to read.
    const toggle = el.type === 'checkbox' || el.type === 'radio';
    baselines.set(el, { value: toggle ? !el.checked : undefined, edited: true });
  }
}

function onPress(e) {
  const btn = e.type === 'submit' ? e.target : e.target?.closest?.('button, a.btn');
  // A confirmation dialog sits between the Save button and the request it confirms.
  if (!btn?.closest?.('main')) return;
  saveScope = btn.closest('form');
}

export function hasUnsavedChanges() {
  for (const [el, base] of baselines) {
    if (!el.isConnected) baselines.delete(el);
    else if (base.edited && valueOf(el) !== base.value) return true;
  }
  return false;
}

export function clearUnsavedChanges() {
  baselines.clear();
}

/** Called after the server accepts a write. */
export function markSaved() {
  for (const el of [...baselines.keys()]) {
    if (!el.isConnected || el.closest('form') === saveScope) baselines.delete(el);
  }
}

/**
 * Run `go` now, or after the user agrees to discard what they typed.
 * @returns {boolean | Promise<boolean>} whether navigation went ahead
 */
export function guardNavigation(go) {
  if (!hasUnsavedChanges()) {
    go();
    return true;
  }
  return confirmAction({
    title: 'Leave without saving?',
    message: 'You have changes on this page that have not been saved. If you leave now, they will be lost.',
    confirmLabel: 'Discard changes',
    cancelLabel: 'Keep editing',
    danger: true,
  }).then((ok) => {
    if (ok) {
      clearUnsavedChanges();
      go();
    }
    return Boolean(ok);
  });
}

/** Remember the address on screen so Back can be undone while the user decides. */
export function rememberUrl() {
  lastUrl = `${location.pathname}${location.search}${location.hash}`;
}

function onPopState(e) {
  if (bypass || !hasUnsavedChanges()) {
    bypass = false;
    rememberUrl();
    return;
  }
  e.stopImmediatePropagation();
  history.pushState(null, '', lastUrl);
  guardNavigation(() => {
    bypass = true;
    history.back();
  });
}

function onBeforeUnload(e) {
  if (!hasUnsavedChanges()) return;
  e.preventDefault();
  e.returnValue = '';
}

/** Start watching. Call before anything else listens for popstate; returns a stop function. */
export function watchUnsavedChanges() {
  rememberUrl();
  document.addEventListener('focusin', onFocusIn);
  document.addEventListener('input', onEdit);
  document.addEventListener('change', onEdit);
  document.addEventListener('click', onPress, true);
  document.addEventListener('submit', onPress, true);
  window.addEventListener('popstate', onPopState, true);
  window.addEventListener('beforeunload', onBeforeUnload);
  return () => {
    document.removeEventListener('focusin', onFocusIn);
    document.removeEventListener('input', onEdit);
    document.removeEventListener('change', onEdit);
    document.removeEventListener('click', onPress, true);
    document.removeEventListener('submit', onPress, true);
    window.removeEventListener('popstate', onPopState, true);
    window.removeEventListener('beforeunload', onBeforeUnload);
    clearUnsavedChanges();
  };
}
