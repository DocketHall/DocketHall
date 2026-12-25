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

import { useCallback, useState } from 'react';
import { api } from '../../../core/api.js';

/** The public voting board: whether it is broadcasting, and sending it changes. */
export default function useBroadcast(agenda, onAgendaUpdated) {
  const [boardErr, setBoardErr] = useState(null);
  const [broadcasting, setBroadcasting] = useState(Boolean(agenda.live_board_active));

  const syncLiveBoard = useCallback(async (patch) => {
    try {
      const live = await api(`/api/agendas/${agenda.id}/live-board`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });
      setBoardErr(null);
      if ('live_board_active' in patch) setBroadcasting(patch.live_board_active);
      // Kept on the agenda so the broadcast is still known after switching tabs.
      onAgendaUpdated?.((cur) => ({ ...cur, ...patch, ...live, id: cur.id }));
      return true;
    } catch (err) {
      setBoardErr({ message: err.message || 'The public voting board could not be updated.', patch });
      return false;
    }
  }, [agenda.id, onAgendaUpdated]);

  return { boardErr, broadcasting, syncLiveBoard };
}
