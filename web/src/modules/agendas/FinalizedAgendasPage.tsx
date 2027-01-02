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

import React, { useMemo, useState } from 'react';
import { listOf } from '../../core/loaded.js';
import { useRows } from '../../core/useApi.js';
import Tag from '../../core/Tag.jsx';
import { formatTime, formatDateOnly, formatDate } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import LoadError from '../../core/LoadError.jsx';
import SearchForm from '../../core/SearchForm.jsx';
import RowActions from '../../core/RowActions.jsx';
import { useFeature } from '../../core/features.js';
import { hasPermission } from '../../core/roles.js';
import type { UserPayload } from '../../core/types.js';
import { SEARCH_LENGTH, hasEveryWord } from '../../core/searchWords.js';
import type { AgendaOut } from '../../core/apiTypes/index.js';

interface FinalizedAgendasPageProps {
  me?: UserPayload | null;
  onNavigate?: (hash: string) => void;
}

export default function FinalizedAgendasPage({ me, onNavigate }: FinalizedAgendasPageProps) {
  const proposalsOn = useFeature('agendas', 'council_submissions');
  const { data, error, reload } = useRows<AgendaOut>('/api/agendas/council', { fallback: 'Agendas could not be loaded.' });
  const agendas = listOf(data);
  const [search, setSearch] = useState('');
  const [bodyFilter, setBodyFilter] = useState('');

  const bodies = useMemo(() => {
    const s = new Set<string>();
    for (const a of agendas) if (a.body) s.add(a.body);
    return Array.from(s);
  }, [agendas]);

  const filtered = useMemo(() => {
    return agendas.filter(a => {
      if (bodyFilter && (a.body || '') !== bodyFilter) return false;
      return hasEveryWord(search, a.title, a.body);
    });
  }, [agendas, search, bodyFilter]);

  return (
    <section id="section-finalized-agendas">
      <div className="between wraps-head">
        <h1 className="flush">Published Agendas</h1>
        {onNavigate && proposalsOn && hasPermission(me, 'agendas.submit') && (
          <button type="button" className="btn sm primary" onClick={() => onNavigate('#council')}>
            Propose Agenda Item &rarr;
          </button>
        )}
      </div>

      <div className="card">
        <div className="row row-end">
          <div className="field field-md">
            <label htmlFor="finalized-search">Search</label>
            <SearchForm label="Published agendas" resultsId="finalized-results">
              <input
                id="finalized-search"
                maxLength={SEARCH_LENGTH}
                type="search"
                placeholder="Filter by meeting or body…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="grow"
              />
            </SearchForm>
          </div>
          {bodies.length > 1 && (
            <div className="field field-md">
              <label htmlFor="finalized-body">Governing Body</label>
              <select id="finalized-body" value={bodyFilter} onChange={(e) => setBodyFilter(e.target.value)}>
                <option value="">All Bodies</option>
                {bodies.map(b => <option key={b} value={b}>{b}</option>)}
              </select>
            </div>
          )}
        </div>
        <div id="finalized-results" role="region" tabIndex={0} aria-label="Published Agendas" className="scroll-x">
        <DataTable aria-label="Published Agendas">
          <thead>
            <tr><th scope="col">Meeting</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Packet &amp; Minutes</th></tr>
          </thead>
          <tbody>
            {error && <tr><td colSpan={6} className="muted"><LoadError message={error} onRetry={reload} /></td></tr>}
            {!data ? (
              !error && <tr><td colSpan={6} className="muted"><span role="status">Loading…</span></td></tr>
            ) : !filtered.length ? (
              <tr><td colSpan={6} className="muted">No published agendas match your filter.</td></tr>
            ) : filtered.map(a => (
              <tr key={a.id}>
                <td>
                  {a.title}
                  {a.amended_at && (
                    <> <Tag tone="warn" title={`Amended ${formatDate(a.amended_at)}`}>Amended</Tag></>
                  )}
                </td>
                <td>{a.body || '—'}</td>
                <td>{formatDateOnly(a.meeting_date, '—')}</td>
                <td>{a.meeting_time ? formatTime(a.meeting_time) : '—'}</td>
                <td>{a.item_count}</td>
                <td>
                  <RowActions label={`More actions for ${a.title}`}>
                    <a className="btn sm primary" aria-label={`Full Packet for ${a.title} (opens in new tab)`} href={`/api/agendas/${a.id}/packet.pdf`} target="_blank" rel="noreferrer">Full Packet<span className="sr-only"> (opens in new tab)</span></a>
                    <a className="btn sm" href={`/app/finalized-agendas/${a.id}`}>My Notes<span className="sr-only"> on {a.title}</span></a>
                    {!a.has_uploaded_packet && (
                      <a className="btn sm" aria-label={`Summary for ${a.title} (opens in new tab)`} href={`/api/agendas/${a.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer">Summary<span className="sr-only"> (opens in new tab)</span></a>
                    )}
                    <a className="btn sm" aria-label={`Download packet for ${a.title}`} href={`/api/agendas/${a.id}/packet.pdf?download=1`}>Download</a>
                    <a className="btn sm" aria-label={`${a.minutes_status === 'approved' ? 'Minutes' : 'Minutes (Draft)'} for ${a.title} (opens in new tab)`} href={`/api/agendas/${a.id}/minutes.pdf`} target="_blank" rel="noreferrer">
                      {a.minutes_status === 'approved' ? 'Minutes' : 'Minutes (Draft)'}
                    <span className="sr-only"> (opens in new tab)</span></a>
                    {safeHttpUrl(a.media_url) && (
                      <a className="btn sm" aria-label={`${a.media_type === 'audio' ? 'Listen Audio' : 'Watch Video'} for ${a.title} (opens in new tab)`} href={safeHttpUrl(a.media_url)} target="_blank" rel="noreferrer">
                        {a.media_type === 'audio' ? 'Listen Audio' : 'Watch Video'}
                      <span className="sr-only"> (opens in new tab)</span></a>
                    )}
                  </RowActions>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      </div>
    </section>
  );
}
