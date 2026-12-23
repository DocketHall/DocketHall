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

import { useState } from 'react';
import { api } from '../api.js';
import { useToast } from '../toast.jsx';
import { EMPTY_FORM } from './constants.js';

/** The new-bill form. Held by the page so that a half-filled bill survives a change of tab. */
export function useCreateBill({ ledger, setTab, loadBills }) {
  const showToast = useToast();
  const [form, setForm] = useState({ ...EMPTY_FORM, bill_type: ledger.types[0] });
  const [lineItemsText, setLineItemsText] = useState('');
  const [saving, setSaving] = useState(false);

  const [createError, setCreateError] = useState(null);
  const handleCreate = async (e) => {
    e.preventDefault();
    setCreateError(null);
    setSaving(true);
    try {
      const line_items = lineItemsText
        .split('\n')
        .map(l => l.trim())
        .filter(Boolean)
        .map(line => {
          const idx = line.lastIndexOf(':');
          if (idx > 0) {
            return { label: line.slice(0, idx).trim(), amount: line.slice(idx + 1).trim() };
          }
          return { label: line, amount: '' };
        });
      const created = await api('/api/payments/bills', {
        method: 'POST',
        body: JSON.stringify({ ...form, line_items }),
      });
      showToast(`Created ${created.reference_number}`, 'ok');
      setForm({ ...EMPTY_FORM, bill_type: ledger.types[0] });
      setLineItemsText('');
      setTab('ledger');
      await loadBills();
    } catch (err) {
      setCreateError(err);
    } finally {
      setSaving(false);
    }
  };

  return { form, setForm, lineItemsText, setLineItemsText, saving, createError, handleCreate };
}
