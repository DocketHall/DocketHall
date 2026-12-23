/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useEffect, useId, useMemo, useRef, useState } from 'react';
import { api } from '../../core/api.js';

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
}) {
  const autoId = useId();
  const baseId = id || `parcel-ac-${autoId}`;
  const [open, setOpen] = useState(false);
  const [activeIdx, setActiveIdx] = useState(-1);
  const [remoteMatches, setRemoteMatches] = useState([]);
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
      api(`/api/permits/parcels?q=${encodeURIComponent(q)}`)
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
      .filter((pr) => (
        (pr.address || '').toLowerCase().includes(q)
        || (pr.parcel_id || '').toLowerCase().includes(q)
        || (pr.owner_name || '').toLowerCase().includes(q)
      ))
      .sort((a, b) => {
        const aStarts = (a.address || '').toLowerCase().startsWith(q) ? 0 : 1;
        const bStarts = (b.address || '').toLowerCase().startsWith(q) ? 0 : 1;
        if (aStarts !== bStarts) return aStarts - bStarts;
        return (a.address || '').localeCompare(b.address || '');
      })
      .slice(0, 12);
  }, [minChars, parcels, q, remoteMatches]);

  const handleSelect = (pr) => {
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
    <div className="u-position-relative u-width-100pct">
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
        className="u-width-100pct"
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
          className="u-position-absolute u-top-100pct u-left-0 u-right-0 u-z-index-30 u-margin-top-4px u-max-height-260px u-overflow-y-auto u-background-surface u-border-1px-solid-slate-300 u-border-radius-8px u-box-shadow-0-8px-24px-rgba-15-23-42-0p12"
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
              className="u-display-flex u-width-100pct u-justify-content-space-between u-align-items-center u-gap-0p6rem u-padding-0p5rem-0p75rem u-text-align-left u-cursor-pointer u-color-inherit" style={{ borderBottom: idx < matches.length - 1 ? '1px solid var(--c-slate-100)' : 'none', background: idx === activeIdx ? 'var(--cd-tint, #eff6ff)' : 'transparent' }}
            >
              <span>
                <strong className="u-display-block u-font-size-0p9rem">{pr.address || pr.parcel_id}</strong>
                {pr.owner_name && (
                  <span className="muted u-font-size-0p78rem">{pr.owner_name}</span>
                )}
              </span>
              <code className="u-font-size-0p78rem u-flex-shrink-0">{pr.parcel_id}</code>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
