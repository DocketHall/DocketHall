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

import React, { useRef, useState } from 'react';
import { formatApiError } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { safeHttpUrl, isExternalHttpUrl } from '../../core/safeUrl.js';
import { publicRequest } from '../../core/publicRequest.js';
import { announce } from '../../core/announce.js';

export default function GlobalSearchBar({ onSelectTab, heroMode = false }) {
  const [q, setQ] = useState('');
  const [results, setResults] = useState(null);
  const [searched, setSearched] = useState('');
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState('');
  const inputRef = useRef(null);

  const runSearch = async (e) => {
    e.preventDefault();
    if (busy) return;
    const term = q.trim();
    if (term.length < 2) {
      setResults(null);
      setHint('Enter at least 2 characters to search.');
      return;
    }
    setHint('');
    setBusy(true);
    try {
      const r = await publicRequest(`/api/public/search?q=${encodeURIComponent(term)}`);
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(d, 'Please try again in a moment.'));
      const found = Array.isArray(d.results) ? d.results : [];
      setSearched(term);
      setResults(found);
      announce(`${found.length} search result${found.length === 1 ? '' : 's'}`);
    } catch (err) {
      setResults(null);
      setHint(`Search is not available right now: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={heroMode ? '' : 'card'} style={{ marginBottom: 0 }}>
      <form onSubmit={runSearch} className={heroMode ? 'hero-search' : 'row'} style={heroMode ? undefined : { alignItems: 'center', gap: '.5rem' }}>
        <div style={{ position: 'relative', flex: '1 1 180px', minWidth: 'min(200px, 100%)', maxWidth: '100%', display: 'flex', alignItems: 'center' }}>
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            width="16"
            height="16"
            fill="none"
            stroke="var(--cd-slate-500)"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ position: 'absolute', left: '.7rem', pointerEvents: 'none' }}
          >
            <circle cx="11" cy="11" r="7" />
            <path d="M21 21l-4.35-4.35" />
          </svg>
          <input
            ref={inputRef}
            type="search"
            aria-label="Search all public services"
            placeholder="Search everything: agendas, City Code, permits, trash, directory, notices…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              if (hint) setHint('');
              if (!e.target.value.trim()) setResults(null);
            }}
            style={{ width: '100%', paddingLeft: '2.15rem' }}
          />
        </div>
        <BusyButton type="submit" className="btn primary" busy={busy} style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            width="14"
            height="14"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <circle cx="11" cy="11" r="7" />
            <path d="M21 21l-4.35-4.35" />
          </svg>
          <span>{busy ? 'Searching…' : 'Search'}</span>
        </BusyButton>
        {results !== null && (
          <button type="button" className="btn" onClick={() => { setQ(''); setResults(null); setHint(''); inputRef.current?.focus(); }}>
            Clear
          </button>
        )}
      </form>
      {/* Mounted before the text so that screen readers pick up changes. */}
      <div role="status">
        {hint && (
          <p style={{ margin: '.45rem 0 0', fontSize: '.84rem', color: heroMode ? 'var(--cd-white)' : 'var(--cd-slate-600)' }}>
            {hint}
          </p>
        )}
      </div>

      {Array.isArray(results) && (
        <div
          className={heroMode ? 'card' : ''}
          style={{
            marginTop: '.75rem',
            borderTop: heroMode ? undefined : '1px solid var(--cd-slate-200)',
            paddingTop: '.65rem',
            textAlign: 'left',
            color: 'var(--cd-slate-900)',
          }}
        >
          {results.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>No matching public items found for &ldquo;{searched}&rdquo;.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem', maxHeight: 340, overflowY: 'auto' }}>
              {results.map((item, idx) => (
                <button
                  key={`${item.module_id}-${idx}`}
                  type="button"
                  onClick={() => {
                    if (item.href && isExternalHttpUrl(item.href)) {
                      window.open(safeHttpUrl(item.href), '_blank', 'noreferrer');
                    } else {
                      onSelectTab(item.tab, item.slug || '');
                    }
                  }}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: '.75rem',
                    width: '100%',
                    textAlign: 'left',
                    padding: '.5rem .65rem',
                    borderRadius: 6,
                    border: '1px solid var(--cd-border-interactive)',
                    background: 'var(--cd-slate-50)',
                    cursor: 'pointer',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem', minWidth: 0 }}>
                    <ServiceIcon id={item.module_id} size={16} badge />
                    <div style={{ minWidth: 0 }}>
                      <div style={{ fontWeight: 600, fontSize: '.92rem', color: 'var(--cd-slate-900)' }}>{item.title}</div>
                      {item.subtitle && <div className="muted" style={{ fontSize: '.8rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.subtitle}</div>}
                    </div>
                  </div>
                  <span className="badge neutral" style={{ flexShrink: 0 }}>{item.module_label}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
