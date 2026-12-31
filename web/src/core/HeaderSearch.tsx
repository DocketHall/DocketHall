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
import BusyButton from './BusyButton.jsx';
import CloseDialogButton from './CloseDialogButton.jsx';
import ModalDialog from './ModalDialog.jsx';
import Tag from './Tag.jsx';
import { publicFetch } from './publicFetch.js';
import { safeHttpUrl } from './safeUrl.js';
import { SEARCH_LENGTH } from './searchWords.js';
import { counted } from './words.js';
import type { ApiError } from './http.js';
import type { SearchResult } from './componentTypes.js';
import type { SearchOut } from './apiTypes/index.js';
/** Address of a search result on pages that cannot switch tabs in place. */
export function searchResultHref(item?: SearchResult | null) {
  const direct = safeHttpUrl(item?.href);
  if (direct) return direct;
  const slug = item?.slug || '';
  return item?.tab ? `/${encodeURIComponent(item.tab)}${slug ? `/${encodeURIComponent(slug)}` : ''}` : '/';
}

interface HeaderSearchProps {
  onClose: () => void;
  onSelectResult?: (item: SearchResult) => void;
}

/** The search of the whole site, under the header. Drawn while it is open. */
export default function HeaderSearch({ onClose, onSelectResult }: HeaderSearchProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState('');
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [searched, setSearched] = useState('');
  const [busy, setBusy] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [hint, setHint] = useState('');

  const runSearch = async (e: FormEvent) => {
    e.preventDefault();
    const term = q.trim();
    if (busy) return;
    if (term.length < 2) {
      setHint('Enter at least 2 characters to search.');
      inputRef.current?.focus();
      return;
    }
    setHint('');
    setBusy(true);
    try {
      const d = await publicFetch<SearchOut>(`/api/public/search?q=${encodeURIComponent(term)}`);
      setSearchError('');
      setSearched(term);
      setResults(Array.isArray(d.results) ? d.results : []);
    } catch (err) {
      setResults(null);
      setSearchError((err as ApiError).status === 429 // publicFetch throws nothing else
        ? 'Too many searches. Please wait a minute and try again.'
        : 'Search is unavailable right now. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog onClose={onClose} className="header-search-overlay" ariaLabel="Search city services" coversPage={false}>
      <div className="header-search-inner">
        {/* eslint-disable-next-line no-restricted-syntax -- a search opens another page */}
        <form role="search" onSubmit={runSearch} className="icon-row">
          <label htmlFor="header-omnibox-input" className="sr-only">Search permits, agendas, code, bills, and records</label>
          <input
            ref={inputRef}
            id="header-omnibox-input"
            maxLength={SEARCH_LENGTH}
            type="search"
            placeholder="Search permits, agendas, city code, bills, or records…"
            value={q}
            onChange={(e) => { setQ(e.target.value); if (hint) setHint(''); }}
            aria-invalid={Boolean(hint) || undefined}
            aria-describedby={hint ? 'header-omnibox-hint' : undefined}
            className="grow"
          />
          <BusyButton type="submit" className="btn sm primary" busy={busy}>{busy ? 'Searching…' : 'Search'}</BusyButton>
          <CloseDialogButton className="btn sm">Close<span className="sr-only"> search</span></CloseDialogButton>
        </form>
        {/* Mounted before any result so that screen readers pick up changes. */}
        <div className="sr-only" role="status">
          {Array.isArray(results)
            ? (results.length === 0 ? `No results found for “${searched}”.` : `${counted(Math.min(results.length, 8), 'result')} shown`)
            : ''}
        </div>
        {hint && <p id="header-omnibox-hint" role="alert" className="gap-above flush-bottom">{hint}</p>}
        {searchError && <p role="alert" className="gap-above flush-bottom">{searchError}</p>}
        {Array.isArray(results) && (
          <div className="stack-sm scroll-y gap-above">
            {results.length === 0 ? (
              <p className="muted flush">No results found for “{searched}”.</p>
            ) : results.slice(0, 8).map((item, idx) => (
              <button
                key={`${item.module_id}-${item.id || idx}`}
                type="button"
                className="item panel"
                onClick={() => {
                  onClose();
                  if (onSelectResult) onSelectResult(item);
                  else window.location.href = safeHttpUrl(searchResultHref(item))!; // searchResultHref gives a safe address
                }}
              >
                <span><strong>{item.title}</strong></span>
                <Tag>{item.module_label}</Tag>
              </button>
            ))}
          </div>
        )}
      </div>
    </ModalDialog>
  );
}
