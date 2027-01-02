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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import Tag from '../../core/Tag.jsx';
import type { FormEvent } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import ServiceIcon from '../../core/ServiceIcon.jsx';
import { safeHttpUrl, isExternalHttpUrl } from '../../core/safeUrl.js';
import { announce } from '../../core/announce.js';
import { useSetQuery } from '../../core/address.js';
import type { SelectTab } from '../types.js';
import type { SearchResult } from '../../core/componentTypes.js';
import { counted } from '../../core/words.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import type { SearchOut } from '../../core/apiTypes/index.js';

const PARAM = 'search';

/** The search is kept in the address, so that Back and a refresh show it again. */
const searchInAddress = () => (new URLSearchParams(location.search).get(PARAM) || '').trim().slice(0, SEARCH_LENGTH);

/** One result of `/api/public/search`. */
export default function GlobalSearchBar({ onSelectTab }: { onSelectTab: SelectTab }) {
  const [q, setQ] = useState(searchInAddress);
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [searched, setSearched] = useState('');
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState('');
  const inputRef = useRef<HTMLInputElement>(null);
  const setQuery = useSetQuery();
  const keepInAddress = (term: string) => setQuery({ [PARAM]: term });

  const find = useCallback(async (term: string) => {
    setHint('');
    setBusy(true);
    try {
      const d = await publicFetch<SearchOut>(`/api/public/search?q=${encodeURIComponent(term)}`, { fallback: 'Please try again in a moment.' });
      const found = Array.isArray(d.results) ? d.results : [];
      setSearched(term);
      setResults(found);
      announce(counted(found.length, 'search result'), { topic: 'results' });
    } catch (err) {
      setResults(null);
      setHint(`Search is not available right now: ${err instanceof Error ? err.message : undefined}`);
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    const term = searchInAddress();
    if (term.length >= 2) void find(term);
  }, [find]);

  const runSearch = (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    const term = q.trim();
    if (term.length < 2) {
      setResults(null);
      setHint('Enter at least 2 characters to search.');
      return;
    }
    keepInAddress(term);
    void find(term);
  };

  const forget = () => {
    setResults(null);
    keepInAddress('');
  };

  return (
    <div>
      {/* eslint-disable-next-line no-restricted-syntax -- a search opens another page */}
      <form onSubmit={runSearch} className="row inline-row">
        <input
            ref={inputRef}
            maxLength={SEARCH_LENGTH}
            type="search"
            aria-label="Search all public services"
            placeholder="Search everything: agendas, City Code, permits, trash, directory, notices…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              if (hint) setHint('');
              if (!e.target.value.trim()) forget();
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
          <button type="button" className="btn" onClick={() => { setQ(''); forget(); setHint(''); inputRef.current?.focus(); }}>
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
                <div key={`${item.module_id}-${idx}`}>
                <button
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
                  <Tag className="nowrap">{item.module_label}</Tag>
                  </div>
                </button>
                {item.file_url && (
                  <a href={item.file_url} target="_blank" rel="noreferrer" className="small-text">
                    Open {item.file_name}<span className="sr-only"> of {item.title} (opens in a new tab)</span>
                  </a>
                )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
