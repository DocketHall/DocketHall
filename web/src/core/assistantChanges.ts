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

import { useEffect, useEffectEvent } from 'react';

const CHANGED = 'dockethall:ai-action';

/** Tell the open screens that the assistant has changed something. */
export function announceAssistantChanges(actions: unknown[]) {
  window.dispatchEvent(new CustomEvent(CHANGED, { detail: actions }));
}

/** Call `reload` each time the assistant has changed something. Returns what stops it. */
export function onAssistantChanges(reload: () => unknown) {
  window.addEventListener(CHANGED, reload);
  return () => window.removeEventListener(CHANGED, reload);
}

/** Load a screen again when the assistant has changed something. If that fails, what is on the screen stays. */
export function useAssistantChanges(reload: () => unknown) {
  const again = useEffectEvent(async () => {
    try { await reload(); } catch { /* the next load by hand says what is wrong */ }
  });
  useEffect(() => onAssistantChanges(() => again()), []);
}
