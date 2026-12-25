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
import type { FormEvent } from 'react';
import { formatApiError } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { safeHttpUrl, isExternalHttpUrl } from '../../core/safeUrl.js';
import { publicRequest } from '../../core/publicRequest.js';
import { announce } from '../../core/announce.js';
import type { SelectTab } from '../types.js';

/** One result of `/api/public/search`. */
interface SearchHit {
  module_id: string;
  module_label: string;
  title: string | null;
  subtitle: string | null;
  tab: string;
  href?: string | null;
  slug?: string | null;
}

export default function GlobalSearchBar({ onSelectTab }: { onSelectTab: SelectTab }) {
  const [q, setQ] = useState('');
  const [results, setResults] = useState<SearchHit[] | null>(null);
  const [searched, setSearched] = useState('');
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);

  const runSearch = async (e: FormEvent) => {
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
      announce(`${found.length} search result${found.length === 1 ? '' : 's'}`, { topic: 'results' });
    } catch (err) {
      setResults(null);
      setHint(`Search is not available right now: ${err instanceof Error ? err.message : undefined}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <form onSubmit={runSearch} className="row inline-row">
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
            className="field-md"
          />
        <BusyButton type="submit" className="btn primary icon-label" busy={busy}>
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
          <p className="muted small-text gap-above-sm flush-bottom">
            {hint}
          </p>
        )}
      </div>

      {Array.isArray(results) && (
        <div className="divided">
          {results.length === 0 ? (
            <p className="muted flush">No matching public items found for &ldquo;{searched}&rdquo;.</p>
          ) : (
            <div className="stack-md scroll-y">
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
                  className="item surface"
                >
                  <div className="head-row">
                  <div className="media-row">
                    <ServiceIcon id={item.module_id} size={16} badge />
                    <div className="shrinkable">
                      <div className="item-title">{item.title}</div>
                      {item.subtitle && <div className="muted small-text">{item.subtitle}</div>}
                    </div>
                  </div>
                  <span className="badge neutral nowrap">{item.module_label}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
