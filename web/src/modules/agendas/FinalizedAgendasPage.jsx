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

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { formatTime12h, formatDateOnly, formatDate } from '../../core/api.js';
import DataTable from '../../core/DataTable.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import LoadError from '../../core/LoadError.jsx';
import RowActions from '../../core/RowActions.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';

export default function FinalizedAgendasPage({ onNavigate }) {
  const [agendas, setAgendas] = useState([]);
  const [search, setSearch] = useState('');
  const [bodyFilter, setBodyFilter] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [loadErr, setLoadErr] = useState('');

  const loadData = useCallback(async () => {
    const ags = await fetchAllPages('/api/agendas/council', { firstPageBare: true });
    setAgendas(Array.isArray(ags) ? ags : []);
    setLoaded(true);
    setLoadErr('');
  }, []);

  const loadFirst = useCallback(() => loadData().catch((e) => setLoadErr(e.message || 'Agendas could not be loaded.')), [loadData]);

  useEffect(() => {
    loadFirst();
  }, [loadFirst]);

  useEffect(() => {
    const onAiAction = () => loadData().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadData]);

  const bodies = useMemo(() => {
    const s = new Set();
    for (const a of agendas) if (a.body) s.add(a.body);
    return Array.from(s);
  }, [agendas]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return agendas.filter(a => {
      if (bodyFilter && (a.body || '') !== bodyFilter) return false;
      if (q && !(a.title || '').toLowerCase().includes(q) && !(a.body || '').toLowerCase().includes(q)) return false;
      return true;
    });
  }, [agendas, search, bodyFilter]);

  return (
    <section id="section-finalized-agendas">
      <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <h1 style={{ margin: 0 }}>Finalized Agendas</h1>
        {onNavigate && (
          <button type="button" className="btn sm primary" onClick={() => onNavigate('#council')}>
            Propose Agenda Item &rarr;
          </button>
        )}
      </div>

      <div className="card">
        <div className="row" style={{ marginBottom: '.85rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 1, minWidth: 180 }}>
            <label htmlFor="finalized-search">Search</label>
            <input
              id="finalized-search"
              type="search"
              placeholder="Filter by meeting or body…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          {bodies.length > 1 && (
            <div className="field" style={{ minWidth: 170 }}>
              <label htmlFor="finalized-body">Governing Body</label>
              <select id="finalized-body" value={bodyFilter} onChange={(e) => setBodyFilter(e.target.value)}>
                <option value="">All Bodies</option>
                {bodies.map(b => <option key={b} value={b}>{b}</option>)}
              </select>
            </div>
          )}
        </div>
        <div role="region" tabIndex={0} aria-label="Finalized Agendas" style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Finalized Agendas">
          <thead>
            <tr><th scope="col">Meeting</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Packet &amp; Minutes</th></tr>
          </thead>
          <tbody>
            {!loaded ? (
              <tr><td colSpan={6} className="muted">{loadErr ? <LoadError message={loadErr} onRetry={() => { setLoadErr(''); loadFirst(); }} /> : <span role="status">Loading…</span>}</td></tr>
            ) : !filtered.length ? (
              <tr><td colSpan={6} className="muted">No finalized agendas match your filter.</td></tr>
            ) : filtered.map(a => (
              <tr key={a.id}>
                <td>
                  {a.title}
                  {a.amended_at && (
                    <> <span className="badge draft" title={`Amended ${formatDate(a.amended_at)}`}>Amended</span></>
                  )}
                </td>
                <td>{a.body || '—'}</td>
                <td>{formatDateOnly(a.meeting_date, '—')}</td>
                <td>{a.meeting_time ? formatTime12h(a.meeting_time) : '—'}</td>
                <td>{a.item_count}</td>
                <td>
                  <RowActions label={`More actions for ${a.title}`}>
                    <a className="btn sm primary" aria-label={`Full Packet for ${a.title} (opens in new tab)`} href={`/api/agendas/${a.id}/packet.pdf`} target="_blank" rel="noreferrer">Full Packet<span className="sr-only"> (opens in new tab)</span></a>
                    <a className="btn sm" aria-label={`Summary for ${a.title} (opens in new tab)`} href={`/api/agendas/${a.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer">Summary<span className="sr-only"> (opens in new tab)</span></a>
                    <a className="btn sm" aria-label={`Download packet for ${a.title} (opens in new tab)`} href={`/api/agendas/${a.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer">Download<span className="sr-only"> (opens in new tab)</span></a>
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
