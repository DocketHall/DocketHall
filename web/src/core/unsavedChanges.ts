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
 * Protects half-filled forms, in the workspace and on the public site. Leaving asks first while something on the
 * page says that it has changes: every form does (`useAppForm` in form.ts), and what is typed or picked outside a
 * form is declared with useUnsavedChanges(). LeaveGuard.tsx asks about links, Back and closing the tab;
 * ModalDialog asks guardDialog() before it closes.
 */
import { useEffect, useRef } from 'react';
import type { RefObject } from 'react';
import { confirmAction } from './ConfirmDialog.jsx';

interface Declared {
  isDirty: () => boolean;
  within: string;
  discard?: () => void;
  form?: RefObject<Element | null>;
  discarded: boolean;
}

/** What is on screen and may have changes. */
const declared = new Set<Declared>();

/** Whether something kept at every address under `within` survives a move to `to`. */
function survives(within: string | null | undefined, to: string) {
  if (!within || !to) return false;
  const path = to.split(/[?#]/)[0];
  return path === within || path.startsWith(`${within}/`);
}

/**
 * Say that there are unsaved changes here. A form with useAppForm does so by itself.
 *
 * @param dirty Whether there are any now. A function is asked at the
 *   moment of leaving, for changes tracked in a ref.
 * @param options.within The address the page keeps this draft under, such as
 *   `/app/users`. Moving to another address under it loses nothing, so it does not ask.
 * @param options.discard Puts the saved values back. Needed when the draft
 *   outlives the move that discards it, as the state of a page does when its tab changes.
 * @param options.form What these changes are in, so that closing a dialog around it asks too.
 */
export function useUnsavedChanges(
  dirty: boolean | (() => boolean), { within = '', discard, form }: { within?: string; discard?: () => void; form?: RefObject<Element | null> } = {},
) {
  const entry = useRef<Declared>({ isDirty: () => false, within: '', discard: undefined, discarded: false });
  useEffect(() => {
    const isDirty = () => Boolean(typeof dirty === 'function' ? dirty() : dirty);
    Object.assign(entry.current, { isDirty, within, discard, form });
    if (!isDirty()) entry.current.discarded = false;
  });
  useEffect(() => {
    const mine = entry.current;
    declared.add(mine);
    return () => { declared.delete(mine); };
  }, []);
}

/** `to` is the address being moved to. Without it, everything on the page counts. */
const atRisk = (to: string) => [...declared].filter((entry) => (
  !entry.discarded && !survives(entry.within, to) && entry.isDirty()
));

export const hasUnsavedChanges = (to = '') => atRisk(to).length > 0;

/**
 * Stop asking about what a move to `to` would lose. For a screen that has already asked in its
 * own words; LeaveGuard.tsx asks about every other move.
 */
export function discardUnsavedChanges(to = '') {
  for (const entry of atRisk(to)) {
    entry.discarded = true;
    entry.discard?.();
  }
}

/**
 * Run `go` now, or after the user agrees to discard what they typed. Use it for what replaces or closes something
 * on screen without a move to another address, such as Cancel. LeaveGuard.tsx asks about every move.
 * `to` is the address being moved to, when only drafts that do not survive the move should count.
 * Returns whether navigation went ahead.
 */
export function guardNavigation(go: () => void, { to = '' }: { to?: string } = {}): boolean | Promise<boolean> {
  if (!hasUnsavedChanges(to)) {
    go();
    return true;
  }
  return askToDiscard(to).then((ok) => {
    if (ok) go();
    return ok;
  });
}

/** Ask whether a move to `to` may lose what was typed. Yes discards it. */
export async function askToDiscard(to = ''): Promise<boolean> {
  const ok = await confirmAction({
    title: 'Leave without saving?',
    message: 'You have changes on this page that have not been saved. If you leave now, they will be lost.',
    confirmLabel: 'Discard changes',
    cancelLabel: 'Keep editing',
    danger: true,
  });
  if (ok) discardUnsavedChanges(to);
  return Boolean(ok);
}

const changedIn = (dialog: Element | null) => [...declared].filter(({ form, isDirty }) => (
  form?.current && dialog?.contains(form.current) && isDirty()
));

/** Whether a form in this dialog has changes. */
export const hasChangesIn = (dialog: Element | null) => changedIn(dialog).length > 0;

/** Run `go`, which closes this dialog or replaces what is in it, once nothing the person entered is lost by it. */
export async function guardDialog(dialog: Element | null, unsaved: boolean, go: () => void) {
  if ((unsaved || hasChangesIn(dialog)) && !(await confirmAction({
    title: 'Discard your changes?',
    message: 'What you entered here has not been saved. If you go on, it will be lost.',
    confirmLabel: 'Discard changes',
    cancelLabel: 'Keep editing',
    danger: true,
  }))) return;
  for (const entry of changedIn(dialog)) entry.discard?.();
  go();
}

function onBeforeUnload(e: BeforeUnloadEvent) {
  if (!hasUnsavedChanges()) return;
  e.preventDefault();
  e.returnValue = '';
}

/** Ask before the tab closes. Returns a function that stops. LeaveGuard.tsx holds links and Back. */
export function watchTabClosing() {
  window.addEventListener('beforeunload', onBeforeUnload);
  return () => window.removeEventListener('beforeunload', onBeforeUnload);
}
