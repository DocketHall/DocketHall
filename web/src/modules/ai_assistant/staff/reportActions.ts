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

import type { ShowToast } from '../../../core/toast.jsx';
import { announceAssistantChanges } from '../../../core/assistantChanges.js';
import type { DoneAction } from '../types.js';

/** Say what the assistant changed, refresh the screens that show it, and open the first of them. */
export function reportActions(
  actions: DoneAction[],
  { showToast, onNavigate }: { showToast: ShowToast; onNavigate?: (route: string) => void },
) {
  if (actions.length === 0) return;
  showToast(actions[0].summary, 'ok');
  announceAssistantChanges(actions);
  if (actions[0].route) {
    onNavigate?.(actions[0].route);
  }
}
