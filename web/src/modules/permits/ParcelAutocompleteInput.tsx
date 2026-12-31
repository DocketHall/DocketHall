/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useMemo } from 'react';
import { ComboBox, Input, Label, ListBox, ListBoxItem, Popover } from 'react-aria-components';
import { listOf, useSettled } from '../../core/loaded.js';
import { hasEveryWord } from '../../core/searchWords.js';
import { useApi } from '../../core/useApi.js';
import type { ParcelOut } from '../../core/apiTypes/index.js';

/** What a parcel is found by. Those that the server finds have the rest of ParcelOut too. */
export type ParcelSuggestion = Pick<ParcelOut, 'parcel_id' | 'address' | 'owner_name'> & Partial<ParcelOut>;

interface ParcelAutocompleteInputProps {
  id?: string;
  label: string;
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
 * A box that suggests the properties that match what is typed; anything else may be typed too.
 * With `parcels` it looks in that list. Otherwise it asks the server.
 */
export default function ParcelAutocompleteInput({
  id,
  label,
  placeholder = 'Search by Parcel ID, Address, or Owner...',
  value,
  onChange,
  onSelect,
  parcels = null,
  minChars = 1,
  type = 'text',
  listboxLabel = 'Matching properties',
}: ParcelAutocompleteInputProps) {
  const q = String(value || '').trim().toLowerCase();

  // Without an answer nothing is suggested, and the address can still be typed.
  const settled = useSettled(q, 100);
  const { data, error, loading } = useApi<ParcelOut[]>(
    parcels === null && settled.length >= minChars ? `/api/permits/parcels?q=${encodeURIComponent(settled)}` : null, { keep: true },
  );
  const found = error ? undefined : data;

  const matches = useMemo(() => {
    if (q.length < minChars) return [];
    const source: ParcelSuggestion[] = parcels ?? listOf(found).slice(0, 12);
    return source
      .filter((pr) => hasEveryWord(q, pr.address, pr.parcel_id, pr.owner_name))
      .sort((a, b) => {
        const aStarts = (a.address || '').toLowerCase().startsWith(q) ? 0 : 1;
        const bStarts = (b.address || '').toLowerCase().startsWith(q) ? 0 : 1;
        if (aStarts !== bStarts) return aStarts - bStarts;
        return (a.address || '').localeCompare(b.address || '');
      })
      .slice(0, 12);
  }, [minChars, parcels, q, found]);

  let nothing = 'No saved property matches.';
  if (error) nothing = 'Suggestions are not available right now.';
  else if (loading || settled !== q) nothing = 'Looking…';

  return (
    <ComboBox
      id={id}
      className="anchor"
      items={matches.map((parcel) => ({ id: parcel.parcel_id || String(parcel.id), parcel }))}
      inputValue={value || ''}
      onInputChange={onChange}
      onSelectionChange={(key) => {
        const chosen = matches.find((pr) => (pr.parcel_id || String(pr.id)) === key);
        if (chosen) onSelect(chosen);
      }}
      selectedKey={null}
      allowsCustomValue
      allowsEmptyCollection={q.length >= minChars}
      menuTrigger="input"
    >
      <Label>{label}</Label>
      <Input type={type} autoComplete="off" placeholder={placeholder} className="input" />
      <Popover offset={0} className="prm-suggestions panel scroll-y">
        <ListBox<{ id: string; parcel: ParcelSuggestion }>
          aria-label={listboxLabel}
          renderEmptyState={() => <p className="muted small-text box-pad-sm flush">{nothing}</p>}
        >
          {({ id: key, parcel: pr }) => (
            <ListBoxItem id={key} textValue={pr.address || pr.parcel_id} className="between prm-suggestion">
              <span>
                <strong className="hint-label">{pr.address || pr.parcel_id}</strong>
                {pr.owner_name && <span className="muted small-text">{pr.owner_name}</span>}
              </span>
              <code className="nowrap">{pr.parcel_id}</code>
            </ListBoxItem>
          )}
        </ListBox>
      </Popover>
    </ComboBox>
  );
}
