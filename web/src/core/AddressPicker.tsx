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

import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { SavedAddress } from './savedAddresses.js';
import Field from './Field.jsx';
import { addressText } from './savedAddresses.js';

interface AddressPickerProps {
  me?: { addresses?: SavedAddress[] } | null;
  use?: 'property' | 'mailing';
  label: string;
  question?: string;
  hint?: string;
  name: string;
  value: string;
  onChange: (text: string) => void;
  /** Takes the address that is filled in without being asked for, so that it does not count as typing. */
  onPrefill?: (text: string) => void;
  required?: boolean;
  prefill?: boolean;
  maxLength?: number;
  className?: string;
}

const QUESTIONS = {
  property: 'Which address is this about?',
  mailing: 'Which address should we use for mail?',
};
const DIFFERENT = 'different';

/**
 * An address box that offers the addresses saved under My Account. The form keeps and sends plain text, so
 * what was sent does not change when a saved address does.
 *
 * With `use="property"` the address is filled in only when a single one is saved: with several, the person says
 * which. With `use="mailing"` it starts as their mailing address. For a property, start `value` empty instead of
 * with `loadKnownContact(me).address`, which is the mailing address. Pass `prefill={false}` where the address is often
 * somebody else's, as in a complaint: the saved ones are offered and none is chosen.
 */
export default function AddressPicker({
  me = null, use = 'property', label, question = QUESTIONS[use], hint, name, value, onChange, onPrefill = onChange, required = false, prefill = true,
  maxLength = 300, className = 'input',
}: AddressPickerProps) {
  const saved = me?.addresses;
  const choices = useMemo(() => (saved || []).map((a) => ({ id: String(a.id), text: addressText(a), address: a })), [saved]);
  const [chosen, setChosen] = useState('');
  const touched = useRef(false);

  // The account may arrive after the form is drawn. What somebody has typed or chosen is left alone.
  useEffect(() => {
    if (!prefill || touched.current || value) return;
    const mailing = use === 'mailing' && choices.find((c) => c.address.is_mailing);
    const start = mailing || (choices.length === 1 ? choices[0] : null);
    if (start) onPrefill(start.text);
  }, [choices, use, prefill, value, onPrefill]);

  const type = (text: string) => {
    touched.current = true;
    onChange(text);
  };
  const box = (
    <Field label={label} hint={hint} required={required}>
      <input
        className={className}
        name={name}
        maxLength={maxLength}
        autoComplete={use === 'mailing' ? 'street-address' : undefined}
        value={value}
        onChange={(e) => {
          // Typing a saved address letter by letter must not take the box away.
          setChosen(DIFFERENT);
          type(e.target.value);
        }}
      />
    </Field>
  );
  if (!choices.length) return box;

  const match = choices.find((c) => c.id === chosen && c.text === value) || choices.find((c) => c.text === value);
  let selected = '';
  if (chosen === DIFFERENT) selected = DIFFERENT;
  else if (match) selected = match.id;
  else if (value) selected = DIFFERENT;

  return (
    <>
      <Field label={question} required={required}>
        <select
          className={className}
          data-field={selected === DIFFERENT ? undefined : name}
          value={selected}
          onChange={(e) => {
            const id = e.target.value;
            setChosen(id);
            type(choices.find((c) => c.id === id)?.text || '');
          }}
        >
          <option value="">Choose an address</option>
          {choices.map((c) => <option key={c.id} value={c.id}>{c.address.label}: {c.text}</option>)}
          <option value={DIFFERENT}>A different address</option>
        </select>
      </Field>
      {selected === DIFFERENT && box}
    </>
  );
}
