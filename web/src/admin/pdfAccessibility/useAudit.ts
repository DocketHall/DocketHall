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
import { api } from '../../core/api.js';
import type { AuditItem, AuditTotals, AuditAnswer } from './types.js';

const SUMMED_COUNTS = [
  'total', 'scanned', 'needs_review', 'human_reviewed', 'needs_attention', 'non_compliant',
  'active_needing_attention', 'companions_approved', 'companions_stale', 'archived_exempt',
] as const;

/** The totals on screen. Nothing is shown until the first answer. */
type ShownTotals = Partial<AuditTotals>;

/** Add one more page of audit results to the totals shown so far. */
function addSummaries(prev: ShownTotals | null, next: ShownTotals): ShownTotals {
  if (!prev) return next;
  const out = { ...next };
  for (const k of SUMMED_COUNTS) out[k] = (prev[k] || 0) + (next[k] || 0);
  out.average_score = out.total
    ? Math.round(((prev.average_score || 0) * (prev.total || 0) + (next.average_score || 0) * (next.total || 0)) / out.total)
    : next.average_score;
  return out;
}

/**
 * The stored PDFs that match the filters, and the totals for those checked so far. Every file is checked again, and the
 * server does that for few people at a time, so it waits until the list is `shown`.
 */
export function useAudit(setWarnings: (warnings: string[]) => void, allowed: boolean, shown: boolean) {
  const [moduleFilter, setModuleFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [triageFilter, setTriageFilter] = useState('all');
  const [loadingAudit, setLoadingAudit] = useState(allowed);
  const [auditErr, setAuditErr] = useState('');
  const [auditSummary, setAuditSummary] = useState<ShownTotals | null>(null);
  const [auditItems, setAuditItems] = useState<AuditItem[]>([]);
  const [complianceDate, setComplianceDate] = useState('');

  const auditSeqRef = useRef(0);
  const loadAudit = useCallback(async (offset: number | null = 0) => {
    if (!allowed) return;
    const seq = ++auditSeqRef.current;
    setLoadingAudit(true);
    setAuditErr('');
    try {
      const qs = new URLSearchParams({ module: moduleFilter, status: statusFilter, triage: triageFilter });
      if (offset) qs.set('offset', String(offset));
      const res = await api<Partial<AuditAnswer>>(`/api/pdf/audit?${qs.toString()}`);
      if (seq !== auditSeqRef.current) return;
      setWarnings(res.warnings || []);
      setComplianceDate(res.compliance_date || '');
      setAuditSummary((prev) => (offset ? addSummaries(prev, res.summary || {}) : (res.summary || null)));
      setAuditItems((prev) => {
        if (!offset) return res.items || [];
        const seen = new Set(prev.map((it) => `${it.source_type}:${it.source_id}`));
        return [...prev, ...(res.items || []).filter((it) => !seen.has(`${it.source_type}:${it.source_id}`))];
      });
    } catch (err) {
      if (seq === auditSeqRef.current) setAuditErr((err as Error).message || 'The stored files could not be checked');
    } finally {
      if (seq === auditSeqRef.current) setLoadingAudit(false);
    }
  }, [moduleFilter, statusFilter, triageFilter, setWarnings, allowed]);

  const loadedWithRef = useRef<typeof loadAudit | null>(null);
  useEffect(() => {
    if (!shown || loadedWithRef.current === loadAudit) return;
    loadedWithRef.current = loadAudit;
    loadAudit();
  }, [shown, loadAudit]);

  /** After a change elsewhere: only a list that was opened can be out of date. */
  const reloadIfOpened = async () => {
    if (loadedWithRef.current) await loadAudit();
  };

  return {
    moduleFilter, setModuleFilter, statusFilter, setStatusFilter, triageFilter, setTriageFilter,
    loadingAudit, auditErr, auditSummary, auditItems, complianceDate, loadAudit, reloadIfOpened,
  };
}
