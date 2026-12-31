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

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import type { ReconciliationOut } from '../apiTypes/index.js';
import type { Reconciliation } from '../componentTypes.js';

/** The GL summary, fetched while its tab is open. */
export function useReconciliation(allTypes: string, tab: string) {
  const [recFrom, setRecFrom] = useState('');
  const [recTo, setRecTo] = useState('');
  const [recType, setRecType] = useState(allTypes);
  const [recStatus, setRecStatus] = useState('');
  const [recError, setRecError] = useState('');
  const [recSummary, setRecSummary] = useState<Reconciliation['recSummary']>([]);
  const [recTotalRows, setRecTotalRows] = useState(0);
  const [recLoading, setRecLoading] = useState(false);

  const recParams = new URLSearchParams({
    ...(recType ? { bill_type: recType } : {}),
    ...(recStatus ? { payment_status: recStatus } : {}),
    ...(recFrom ? { date_from: recFrom } : {}),
    ...(recTo ? { date_to: recTo } : {}),
  }).toString();

  const recSeqRef = useRef(0);

  const loadReconciliation = useCallback(async () => {
    const seq = ++recSeqRef.current;
    setRecLoading(true);
    setRecError('');
    try {
      const qs = recParams ? `?${recParams}` : '';
      const res = await api<ReconciliationOut>(`/api/payments/reconciliation${qs}`);
      if (seq !== recSeqRef.current) return;
      setRecSummary(res.summary || []);
      setRecTotalRows(res.total_rows || 0);
    } catch (err) {
      if (seq === recSeqRef.current) setRecError((err as Error).message || 'Failed to load reconciliation');
    } finally {
      if (seq === recSeqRef.current) setRecLoading(false);
    }
  }, [recParams]);

  useEffect(() => {
    if (tab === 'reconciliation') void loadReconciliation();
  }, [tab, loadReconciliation]);

  return {
    recFrom, setRecFrom, recTo, setRecTo, recType, setRecType, recStatus, setRecStatus, recError,
    recSummary, recTotalRows, recLoading, recParams, loadReconciliation,
  };
}
