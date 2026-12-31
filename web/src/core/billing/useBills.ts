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
import { useToast } from '../toast.jsx';
import { BILLS_PAGE_SIZE } from './constants.js';
import type { BillRecord } from '../componentTypes.js';
import type { BillOut } from '../apiTypes/index.js';

/** The ledger's bills, newest first, narrowed by the filters and fetched a page at a time. */
export function useBills(allTypes: string) {
  const showToast = useToast();
  const [bills, setBills] = useState<BillRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [typeFilter, setTypeFilter] = useState(allTypes);
  const [statusFilter, setStatusFilter] = useState('');
  const [q, setQ] = useState('');

  const billsSeqRef = useRef(0);

  const fetchBills = useCallback(async (offset: number): Promise<BillRecord[]> => {
    const params = new URLSearchParams({ limit: String(BILLS_PAGE_SIZE) });
    if (offset) params.set('offset', String(offset));
    if (typeFilter) params.set('bill_type', typeFilter);
    if (statusFilter) params.set('payment_status', statusFilter);
    if (q.trim()) params.set('q', q.trim());
    const data = await api<BillOut[]>(`/api/payments/bills?${params.toString()}`);
    return Array.isArray(data) ? data : [];
  }, [typeFilter, statusFilter, q]);

  const loadBills = useCallback(async () => {
    const seq = ++billsSeqRef.current;
    setLoading(true);
    setLoadingMore(false);
    try {
      const rows = await fetchBills(0);
      if (seq !== billsSeqRef.current) return;
      setBills(rows);
      setHasMore(rows.length === BILLS_PAGE_SIZE);
      setLoadError('');
    } catch (err) {
      if (seq === billsSeqRef.current) setLoadError((err as Error).message || 'Failed to load bills');
    } finally {
      if (seq === billsSeqRef.current) setLoading(false);
    }
  }, [fetchBills]);

  const loadOlderBills = async () => {
    const seq = billsSeqRef.current;
    setLoadingMore(true);
    try {
      const rows = await fetchBills(bills.length);
      if (seq !== billsSeqRef.current) return;
      setBills((prev) => {
        const seen = new Set(prev.map((b) => b.id));
        return [...prev, ...rows.filter((b) => !seen.has(b.id))];
      });
      setHasMore(rows.length === BILLS_PAGE_SIZE);
    } catch (err) {
      showToast((err as Error).message || 'Failed to load older bills', 'error');
    } finally {
      if (seq === billsSeqRef.current) setLoadingMore(false);
    }
  };

  useEffect(() => {
    void loadBills();
  }, [loadBills]);

  return {
    bills, loading, loadError, hasMore, loadingMore, typeFilter, setTypeFilter, statusFilter,
    setStatusFilter, q, setQ, loadBills, loadOlderBills,
  };
}
