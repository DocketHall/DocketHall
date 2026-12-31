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
 * Protects half-filled forms, in the workspace and on the public site. Every field the user edits
 * inside <main>, or in a dialog, is compared with the value it had when they first focused it, so
 * no page has to opt in. ModalDialog asks guardDialog() before it closes.
 *
 * A successful save clears the fields it covered: api() and publicFetch() call markSaved() after every
 * accepted write, and the last form or button used decides which fields those were. Give
 * each thing that is saved on its own a <form>, so saving one leaves edits in the others.
 *
 * What fields alone cannot show, a screen declares with useUnsavedChanges(): changes made with
 * buttons, and drafts the page keeps while their fields are off screen. A dialog declares them
 * with its `unsaved` prop.
 *
 * - `data-no-unsaved` on a control or wrapper: never worth a warning, such as a number to look up, or declared by its screen.
 * - `data-unsaved-within="/app/x"` on a wrapper: its fields stay on screen at every address
 *   under /app/x, so moving between those addresses does not ask about them.
 */
import { useEffect, useRef } from 'react';
import { confirmAction } from './ConfirmDialog.jsx';
import { setAfterWrite } from './http.js';
import { addressOnScreen, beforeBackForward, noteAddress, pushUrl } from './router.js';

/** A field somebody can type in: a form control, or an element with `contenteditable`. */
type Field = HTMLElement & Partial<Pick<HTMLInputElement, 'type' | 'checked' | 'files' | 'value' | 'labels'>>;

interface Declared {
  isDirty: () => boolean;
  within: string;
  discard?: () => void;
  discarded: boolean;
}

const baselines = new Map<Field, { value: unknown; edited: boolean }>();
/** What screens declare with useUnsavedChanges. */
const declared = new Set<Declared>();
let saveScope: Element | null = null;
let bypass = false;

/** A ModalDialog. A question is not one: what is typed there is an answer. */
const DIALOG = '[data-dialog-fields]';
const FILTER_NAME = /^\s*(search|filter|find|jump)\b/i;
const TEXT_TYPES = new Set(['text', 'email', 'tel', 'url', 'number', 'password', '']);

function fieldOf(target: EventTarget | null) {
  // The events listened to here come from elements, or from nodes without `closest`.
  return (target as Element | null)?.closest?.<HTMLElement>('input, textarea, select, [contenteditable="true"]') || null;
}

function isTracked(el: Field | null): el is Field {
  if (!el || !el.closest(`main, ${DIALOG}`) || el.closest('[data-no-unsaved], [role="search"]')) return false;
  if (el.type === 'search' || el.type === 'hidden') return false;
  const names = [el.getAttribute('aria-label'), el.getAttribute('placeholder'), el.labels?.[0]?.textContent];
  if (names.some((name) => FILTER_NAME.test(name || ''))) return false;
  if (el.closest(`form, ${DIALOG}`)) return true;
  // Outside a form, dropdowns, checkboxes and dates are usually list filters.
  return isTextField(el) || el.isContentEditable || el.hasAttribute('contenteditable');
}

function isTextField(el: Field) {
  return el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && TEXT_TYPES.has(el.getAttribute('type') || ''));
}

function valueOf(el: Field) {
  if (el.type === 'checkbox' || el.type === 'radio') return el.checked;
  if (el.type === 'file') return el.files?.length || 0;
  return 'value' in el ? el.value : el.innerHTML;
}

function onFocusIn(e: Event) {
  const el = fieldOf(e.target);
  // A value that changed while untouched (the page loaded, another record opened) is the new start.
  if (isTracked(el) && !baselines.get(el)?.edited) baselines.set(el, { value: valueOf(el), edited: false });
}

function onEdit(e: Event) {
  const el = fieldOf(e.target);
  if (!isTracked(el)) return;
  const known = baselines.get(el);
  if (known) {
    known.edited = true;
  } else {
    // Safari does not focus a checkbox on click, so there is no earlier value to read.
    const toggle = el.type === 'checkbox' || el.type === 'radio';
    // Text in a field nobody has entered was put there by the browser's autofill, not typed.
    if (!toggle && isTextField(el) && el !== document.activeElement) return;
    baselines.set(el, { value: toggle ? !el.checked : undefined, edited: true });
  }
}

function onPress(e: Event) {
  const target = e.target as Element | null;
  const btn = e.type === 'submit' ? target : target?.closest?.('button, a.btn');
  // A question sits between the Save button and the request it confirms.
  if (!btn?.closest?.(`main, ${DIALOG}`)) return;
  saveScope = scopeOf(btn);
}

/** What is saved together: a form, else a dialog, else what the page has outside its forms. */
const scopeOf = (el: Element) => el.closest('form') || el.closest(DIALOG);

/** Whether something kept at every address under `within` survives a move to `to`. */
function survives(within: string | null | undefined, to: string) {
  if (!within || !to) return false;
  const path = to.split(/[?#]/)[0];
  return path === within || path.startsWith(`${within}/`);
}

/**
 * Tell the guard about unsaved changes it cannot see for itself.
 *
 * @param dirty Whether there are any now. A function is asked at the
 *   moment of leaving, for changes tracked in a ref.
 * @param options.within The address the page keeps this draft under, such as
 *   `/app/users`. Moving to another address under it loses nothing, so it does not ask.
 * @param options.discard Puts the saved values back. Needed when the draft
 *   outlives the move that discards it, as the state of a page does when its tab changes.
 */
export function useUnsavedChanges(
  dirty: boolean | (() => boolean), { within = '', discard }: { within?: string; discard?: () => void } = {},
) {
  const entry = useRef<Declared>({ isDirty: () => false, within: '', discard: undefined, discarded: false });
  useEffect(() => {
    const isDirty = () => Boolean(typeof dirty === 'function' ? dirty() : dirty);
    Object.assign(entry.current, { isDirty, within, discard });
    if (!isDirty()) entry.current.discarded = false;
  });
  useEffect(() => {
    const mine = entry.current;
    declared.add(mine);
    return () => { declared.delete(mine); };
  }, []);
}

const fieldsAtRisk = (to: string) => [...baselines.keys()].filter((el) => (
  !survives(el.closest('[data-unsaved-within]')?.getAttribute('data-unsaved-within'), to)
));

const declaredAtRisk = (to: string) => [...declared].filter((entry) => (
  !entry.discarded && !survives(entry.within, to) && entry.isDirty()
));

function isEdited(el: Field) {
  const base = baselines.get(el);
  return Boolean(base?.edited) && valueOf(el) !== base?.value;
}

const fieldsIn = (dialog: Element | null) => [...baselines.keys()].filter((el) => dialog?.contains(el));

/** Whether a field in this dialog differs from what it was when the person came to it. */
export const hasEditedFields = (dialog: Element | null) => fieldsIn(dialog).some(isEdited);

/** `to` is the address being moved to. Without it, everything on the page counts. */
export function hasUnsavedChanges(to = '') {
  for (const el of baselines.keys()) if (!el.isConnected) baselines.delete(el);
  return declaredAtRisk(to).length > 0 || fieldsAtRisk(to).some(isEdited);
}

/**
 * Stop asking about what a move to `to` would lose. For a screen that has already asked in its
 * own words; otherwise use guardNavigation.
 */
export function discardUnsavedChanges(to = '') {
  // Listed first: a dialog declares the fields that are forgotten here.
  const declaredNow = declaredAtRisk(to);
  for (const el of fieldsAtRisk(to)) baselines.delete(el);
  for (const entry of declaredNow) {
    entry.discarded = true;
    entry.discard?.();
  }
}

/** Called after the server accepts a write. */
export function markSaved() {
  for (const el of [...baselines.keys()]) {
    if (!el.isConnected) baselines.delete(el);
    else if (scopeOf(el) === saveScope) {
      // Focus stays in a field saved with Enter, so typing on starts from what was saved.
      if (el === document.activeElement) baselines.set(el, { value: valueOf(el), edited: false });
      else baselines.delete(el);
    }
  }
}

/**
 * Run `go` now, or after the user agrees to discard what they typed. Use it for everything
 * that replaces or closes what is on screen: another record, Close, Back to the list.
 * `to` is the address being moved to, when only drafts that do not survive the move should count.
 * Returns whether navigation went ahead.
 */
export function guardNavigation(go: () => void, { to = '' }: { to?: string } = {}): boolean | Promise<boolean> {
  if (!hasUnsavedChanges(to)) {
    // The same fields may show another record next, so forget the values they started with.
    discardUnsavedChanges(to);
    go();
    return true;
  }
  return confirmAction({
    title: 'Leave without saving?',
    message: 'You have changes on this page that have not been saved. If you leave now, they will be lost.',
    confirmLabel: 'Discard changes',
    cancelLabel: 'Keep editing',
    danger: true,
  }).then((ok: unknown) => {
    if (ok) {
      discardUnsavedChanges(to);
      go();
    }
    return Boolean(ok);
  });
}

/** Run `go`, which closes this dialog or replaces what is in it, once nothing the person entered is lost by it. */
export async function guardDialog(dialog: Element | null, unsaved: boolean, go: () => void) {
  if ((unsaved || hasEditedFields(dialog)) && !(await confirmAction({
    title: 'Discard your changes?',
    message: 'What you entered here has not been saved. If you go on, it will be lost.',
    confirmLabel: 'Discard changes',
    cancelLabel: 'Keep editing',
    danger: true,
  }))) return;
  for (const el of fieldsIn(dialog)) baselines.delete(el);
  go();
}

function onPopState(e: PopStateEvent) {
  const to = location.pathname;
  if (bypass || !hasUnsavedChanges(to)) {
    bypass = false;
    discardUnsavedChanges(to);
    noteAddress();
    return;
  }
  e.stopImmediatePropagation();
  pushUrl(addressOnScreen()); // Back is undone while the person decides
  void guardNavigation(() => {
    bypass = true;
    history.back();
  }, { to });
}

function onBeforeUnload(e: BeforeUnloadEvent) {
  if (!hasUnsavedChanges()) return;
  e.preventDefault();
  e.returnValue = '';
}

let watchers = 0;

/** Notice what is typed. Both sites do so all the time, and a ModalDialog while it is open. */
export function watchFields() {
  watchers += 1;
  // Adding the same listener again changes nothing.
  document.addEventListener('focusin', onFocusIn);
  document.addEventListener('input', onEdit);
  document.addEventListener('change', onEdit);
  document.addEventListener('click', onPress, true);
  document.addEventListener('submit', onPress, true);
  return () => {
    watchers -= 1;
    if (watchers) return;
    document.removeEventListener('focusin', onFocusIn);
    document.removeEventListener('input', onEdit);
    document.removeEventListener('change', onEdit);
    document.removeEventListener('click', onPress, true);
    document.removeEventListener('submit', onPress, true);
    baselines.clear();
  };
}

/** Start watching. Call before anything else listens for popstate; returns a stop function. */
export function watchUnsavedChanges() {
  noteAddress();
  const stopFields = watchFields();
  const stopHoldingBack = beforeBackForward(onPopState);
  window.addEventListener('beforeunload', onBeforeUnload);
  return () => {
    stopFields();
    stopHoldingBack();
    window.removeEventListener('beforeunload', onBeforeUnload);
  };
}

/** For whatever draws a whole site: typed text is not lost by Back, a link or closing the tab without a question. */
export function useUnsavedWarning() {
  useEffect(() => {
    const stop = watchUnsavedChanges();
    setAfterWrite(markSaved);
    return () => {
      setAfterWrite(null);
      stop();
    };
  }, []);
}
