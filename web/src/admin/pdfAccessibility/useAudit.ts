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

import { useEffect, useRef, useState } from 'react';
import { api } from '../../core/api.js';
import type { ApiError } from '../../core/http.js';
import { listOf, useLoaded } from '../../core/loaded.js';
import type { AuditItem, AuditTotals, AuditAnswer } from './types.js';

const SUMMED_COUNTS = [
  'total', 'scanned', 'needs_review', 'human_reviewed', 'needs_attention', 'non_compliant',
  'active_needing_attention', 'companions_approved', 'companions_stale', 'archived_exempt',
] as const;

/** Add one more page of audit results to the totals shown so far. */
function addSummaries(prev: AuditTotals, next: AuditTotals): AuditTotals {
  const out = { ...next };
  for (const k of SUMMED_COUNTS) out[k] = (prev[k] || 0) + (next[k] || 0);
  out.average_score = out.total
    ? Math.round(((prev.average_score || 0) * (prev.total || 0) + (next.average_score || 0) * (next.total || 0)) / out.total)
    : next.average_score;
  return out;
}

const keyOf = (item: AuditItem) => `${item.source_type}:${item.source_id}`;

function addPage(now: AuditAnswer, more: AuditAnswer): AuditAnswer {
  const seen = new Set(now.items.map(keyOf));
  return { ...more, summary: addSummaries(now.summary, more.summary), items: [...now.items, ...more.items.filter((it) => !seen.has(keyOf(it)))] };
}

// A scan goes on when its page is closed, and only a few may run. A page that is opened meanwhile asks again until one
// ends, for longer than a scan may take. After that it is an error.
const ASK_AGAIN_MS = 10_000;
const MOST_TRIES = 12;

/** The answer of the server. While it has no room, `onBusy` is called and it is asked again, until nobody waits for it any more. */
async function askWhenThereIsRoom(address: string, wanted: () => boolean, onBusy: () => void) {
  for (let tries = 1; ; tries += 1) {
    try {
      return await api<AuditAnswer>(address);
    } catch (err) {
      if ((err as ApiError).status !== 503 || tries === MOST_TRIES || !wanted()) throw err;
      onBusy();
      await new Promise((resolve) => { setTimeout(resolve, ASK_AGAIN_MS); });
      if (!wanted()) throw err;
    }
  }
}

/**
 * The stored PDFs that match the filters, and the totals for those checked so far. Every file is checked again, and the
 * server does that for few people at a time, so it waits until the list has been `opened`.
 */
export function useAudit(opened: boolean) {
  const [moduleFilter, setModuleFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [triageFilter, setTriageFilter] = useState('all');
  const address = opened ? `/api/pdf/audit?${new URLSearchParams({ module: moduleFilter, status: statusFilter, triage: triageFilter })}` : null;
  const [waitingForScan, setWaitingForScan] = useState(false);
  const [checkingMore, setCheckingMore] = useState(false);
  const [moreErr, setMoreErr] = useState('');

  const onScreen = useRef<string | null>(null);
  useEffect(() => {
    onScreen.current = address;
    return () => { onScreen.current = null; };
  }, [address]);
  const newest = useRef<Record<string, number>>({});
  const scan = (list: string, offset = 0) => {
    const at = offset ? `${list}&offset=${offset}` : list;
    const mine = (newest.current[at] ?? 0) + 1;
    newest.current[at] = mine;
    setWaitingForScan(false);
    setMoreErr('');
    return askWhenThereIsRoom(at, () => onScreen.current === list && newest.current[at] === mine, () => setWaitingForScan(true));
  };
  const audit = useLoaded<AuditAnswer>('one', address, (at) => scan(at), { keep: true, fallback: 'The stored files could not be checked' });
  const auditSummary = audit.data?.summary;

  /** The server says where it stopped, because it counts the files it checked and not the ones that match. */
  const checkMore = async () => {
    const offset = auditSummary?.next_offset;
    if (!address || !offset) return;
    setCheckingMore(true);
    try {
      const more = await scan(address, offset);
      audit.change((now) => (now.summary.next_offset === offset ? addPage(now, more) : now));
    } catch (err) {
      if (onScreen.current === address) setMoreErr((err as Error).message || 'The stored files could not be checked');
    } finally {
      setCheckingMore(false);
    }
  };

  const loadingAudit = audit.asking || checkingMore;
  return {
    moduleFilter, setModuleFilter, statusFilter, setStatusFilter, triageFilter, setTriageFilter,
    loadingAudit, waitingForScan: loadingAudit && waitingForScan, auditErr: audit.error || moreErr, auditSummary,
    auditItems: listOf(audit.data?.items), complianceDate: audit.data?.compliance_date || '', warnings: audit.data?.warnings,
    loadAudit: audit.reload, checkMore,
  };
}
