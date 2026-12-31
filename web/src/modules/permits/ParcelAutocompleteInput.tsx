/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { api } from '../../core/api.js';
import { hasEveryWord } from '../../core/searchWords.js';
import type { ParcelOut } from '../../core/apiTypes/index.js';

/** What a suggestion needs to be listed and found. */
/** What a parcel is found by. Those that the server finds have the rest of ParcelOut too. */
export type ParcelSuggestion = Pick<ParcelOut, 'parcel_id' | 'address' | 'owner_name'> & Partial<ParcelOut>;

interface ParcelAutocompleteInputProps {
  id?: string;
  placeholder?: string;
  value?: string;
  onChange: (value: string) => void;
  onSelect: (parcel: ParcelSuggestion) => void;
  parcels?: ParcelSuggestion[] | null;
  minChars?: number;
  type?: string;
  listboxLabel?: string;
}

/**
 * Reusable parcel/address autocomplete input.
 * When `parcels` is supplied, filters that list in memory; otherwise queries
 * `/api/permits/parcels?q=...` as the user types.
 */
export default function ParcelAutocompleteInput({
  id,
  placeholder = 'Search by Parcel ID, Address, or Owner...',
  value,
  onChange,
  onSelect,
  parcels = null,
  minChars = 1,
  type = 'text',
  listboxLabel = 'Matching properties',
}: ParcelAutocompleteInputProps) {
  const autoId = useId();
  const baseId = id || `parcel-ac-${autoId}`;
  const [open, setOpen] = useState(false);
  const [activeIdx, setActiveIdx] = useState(-1);
  const [remoteMatches, setRemoteMatches] = useState<ParcelSuggestion[]>([]);
  const reqSeqRef = useRef(0);

  const q = String(value || '').trim().toLowerCase();

  useEffect(() => {
    if (parcels !== null) return undefined;
    const seq = ++reqSeqRef.current;
    if (q.length < minChars) {
      setRemoteMatches([]);
      return undefined;
    }
    const timer = setTimeout(() => {
      api<ParcelOut[]>(`/api/permits/parcels?q=${encodeURIComponent(q)}`)
        .then((list) => {
          if (reqSeqRef.current === seq) {
            setRemoteMatches(Array.isArray(list) ? list.slice(0, 12) : []);
          }
        })
        .catch(() => {
          if (reqSeqRef.current === seq) setRemoteMatches([]);
        });
    }, 100);
    return () => clearTimeout(timer);
  }, [minChars, parcels, q]);

  const matches = useMemo(() => {
    if (q.length < minChars) return [];
    const source = parcels !== null ? parcels : remoteMatches;
    return source
      .filter((pr) => hasEveryWord(q, pr.address, pr.parcel_id, pr.owner_name))
      .sort((a, b) => {
        const aStarts = (a.address || '').toLowerCase().startsWith(q) ? 0 : 1;
        const bStarts = (b.address || '').toLowerCase().startsWith(q) ? 0 : 1;
        if (aStarts !== bStarts) return aStarts - bStarts;
        return (a.address || '').localeCompare(b.address || '');
      })
      .slice(0, 12);
  }, [minChars, parcels, q, remoteMatches]);

  const handleSelect = (pr: ParcelSuggestion) => {
    setOpen(false);
    setActiveIdx(-1);
    onSelect(pr);
  };

  const listboxId = `${baseId}-listbox`;
  const isExpanded = open && q.length >= minChars && matches.length > 0;
  const activeOptionId = isExpanded && activeIdx >= 0 && matches[activeIdx]
    ? `${baseId}-opt-${activeIdx}`
    : undefined;

  return (
    <div className="anchor">
      <input
        id={id}
        type={type}
        autoComplete="off"
        role="combobox"
        aria-expanded={isExpanded}
        aria-controls={listboxId}
        aria-activedescendant={activeOptionId}
        aria-autocomplete="list"
        placeholder={placeholder}
        value={value}
        className="input"
        onFocus={() => {
          if (q.length >= minChars) setOpen(true);
        }}
        onBlur={() => {
          setTimeout(() => {
            setOpen(false);
            setActiveIdx(-1);
          }, 120);
        }}
        onChange={(e) => {
          onChange(e.target.value);
          setOpen(true);
          setActiveIdx(-1);
        }}
        onKeyDown={(e) => {
          if (!open || matches.length === 0) return;
          if (e.key === 'ArrowDown') {
            e.preventDefault();
            setActiveIdx((i) => (i + 1) % matches.length);
          } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            setActiveIdx((i) => (i <= 0 ? matches.length - 1 : i - 1));
          } else if (e.key === 'Enter' && activeIdx >= 0 && matches[activeIdx]) {
            e.preventDefault();
            handleSelect(matches[activeIdx]);
          } else if (e.key === 'Escape') {
            setOpen(false);
            setActiveIdx(-1);
          }
        }}
      />
      {isExpanded && (
        <div
          id={listboxId}
          role="listbox"
          aria-label={listboxLabel}
          className="prm-suggestions panel scroll-y"
        >
          {matches.map((pr, idx) => (
            <div
              key={pr.id || pr.parcel_id}
              id={`${baseId}-opt-${idx}`}
              role="option"
              aria-selected={idx === activeIdx}
              onMouseDown={(e) => {
                e.preventDefault();
              }}
              onClick={() => {
                handleSelect(pr);
              }}
              style={{
                display: 'flex',
                width: '100%',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '.6rem',
                padding: '.5rem .75rem',
                borderBottom: idx < matches.length - 1 ? '1px solid var(--cd-slate-100)' : 'none',
                background: idx === activeIdx ? 'var(--cd-tint)' : 'transparent',
                textAlign: 'left',
                cursor: 'pointer',
                color: 'inherit',
              }}
            >
              <span>
                <strong className="hint-label">{pr.address || pr.parcel_id}</strong>
                {pr.owner_name && (
                  <span className="muted small-text">{pr.owner_name}</span>
                )}
              </span>
              <code className="nowrap">{pr.parcel_id}</code>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
