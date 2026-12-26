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

/* What a tab left open does when an update has replaced the files it was going to load. */

import { hasUnsavedChanges } from './unsavedChanges.js';

const RELOADED_FROM = 'dockethall:reloaded-from';
const missing = new WeakSet<object>();
const typedIn = new Set<HTMLElement>();

/** Whether this error is a part of the site that could not be loaded. */
export const isMissingPart = (error: unknown) => typeof error === 'object' && error !== null && missing.has(error);

const textOf = (el: HTMLElement) => ('value' in el ? String(el.value) : el.textContent || '');

/** Whether a reload would lose something: a staff form's changes, or words typed anywhere on the page. */
function wouldLoseWork() {
  for (const el of typedIn) if (!el.isConnected) typedIn.delete(el);
  return hasUnsavedChanges() || [...typedIn].some((el) => textOf(el).trim() !== '');
}

/** The built script this page runs, which has another name after an update. */
const runningBuild = () => document.querySelector<HTMLScriptElement>('script[type="module"][src]')?.src || 'unknown';

/** Remember that this build was reloaded. False when it was already, or when the browser cannot remember it. */
function firstReloadOfThisBuild() {
  try {
    if (sessionStorage.getItem(RELOADED_FROM) === runningBuild()) return false;
    sessionStorage.setItem(RELOADED_FROM, runningBuild());
    return true;
  } catch {
    return false;
  }
}

/**
 * Reload once when a part of the site cannot be loaded, unless that would lose what somebody typed.
 * Call it before anything is drawn. Returns a stop function.
 */
export function watchForUpdates(reload: () => void = () => window.location.reload()) {
  const onInput = (e: Event) => {
    const el = e.target as HTMLElement; // only elements send input events
    if ((el as HTMLInputElement).type !== 'search') typedIn.add(el);
  };
  // Vite sends this for every import() that fails. The error still reaches whoever asked for the part.
  const onMissing = (e: Event) => {
    const error = (e as Event & { payload?: unknown }).payload;
    if (typeof error === 'object' && error !== null) missing.add(error);
    if (navigator.onLine !== false && !wouldLoseWork() && firstReloadOfThisBuild()) reload();
  };
  document.addEventListener('input', onInput);
  window.addEventListener('vite:preloadError', onMissing);
  return () => {
    document.removeEventListener('input', onInput);
    window.removeEventListener('vite:preloadError', onMissing);
    typedIn.clear();
  };
}
