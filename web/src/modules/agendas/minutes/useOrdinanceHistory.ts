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

import { useState } from 'react';
import { api } from '../../../core/api.js';
import type { OrdinanceRecord } from '../types.js';
import type { OrdinanceHistoryOut } from '../../../core/apiTypes/index.js';

export default function useOrdinanceHistory() {
  const [ordinancesErr, setOrdinancesErr] = useState('');
  const [ordinances, setOrdinances] = useState<OrdinanceRecord[]>([]);
  const [showOrdinances, setShowOrdinances] = useState(false);

  async function loadOrdinances() {
    setOrdinancesErr('');
    try {
      const d = await api<OrdinanceHistoryOut>('/api/agendas/ordinance-history');
      setOrdinances(d.items || []);
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setOrdinancesErr((err as Error).message || 'The passage history could not be loaded.');
    }
  }

  function toggleOrdinances() {
    if (!showOrdinances) void loadOrdinances();
    setShowOrdinances(!showOrdinances);
  }

  return { ordinancesErr, ordinances, showOrdinances, loadOrdinances, toggleOrdinances };
}
