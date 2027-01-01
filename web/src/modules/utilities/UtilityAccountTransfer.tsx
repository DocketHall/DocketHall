/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React from 'react';
import { useWatch } from 'react-hook-form';
import RequiredMark from '../../core/RequiredMark.jsx';
import { api, formatMoney } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import type { UtilityAccount } from './types.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';
import type { AccountTransferOut } from '../../core/apiTypes/index.js';

const lowerThanLast = (account: UtilityAccount, reading: string) => reading !== '' && Number(reading) < Number(account.last_read_value || 0);

/** The handover of one account's meter to a new resident. */
export default function UtilityTransferForm({ account, onClose }: { account: UtilityAccount; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: {
      new_customer_name: '',
      new_customer_email: '',
      new_account_number: '',
      final_read_value: String(account.last_read_value ?? ''),
      final_read_date: '',
      meter_replaced: false,
      notes: '',
    },
    send: (values) => api<AccountTransferOut>(`/api/utilities/accounts/${account.id}/transfer`, {
      method: 'POST',
      body: JSON.stringify({
        new_customer_name: values.new_customer_name.trim(),
        new_customer_email: values.new_customer_email.trim(),
        new_account_number: values.new_account_number.trim(),
        final_read_value: values.final_read_value !== '' ? Number(values.final_read_value) : null,
        final_read_date: values.final_read_date.trim(),
        meter_replaced: lowerThanLast(account, values.final_read_value) && values.meter_replaced,
        notes: values.notes.trim(),
      }),
    }),
    done: async (res) => {
      showToast(`Transferred meter to ${res.new_account.account_number}`, 'ok');
      onClose();
      await refresh('/api/utilities');
    },
  });
  const reading = useWatch({ control: form.control, name: 'final_read_value' });
  return (
    <Form of={form} className="card box-info">
      <h2>
        Transfer Service: {account.service_address || account.account_number} (Meter {account.meter_id || '—'})
      </h2>
      <p className="muted small-text">
        Closes outgoing account <code>{account.account_number}</code> ({account.customer_name}, balance {formatMoney(Number(account.previous_balance || 0))}) and opens a new active account for the incoming resident.
      </p>
      <div className="row gap-below-sm">
        <label className="field field-grow"><span>New Resident Name<RequiredMark /></span><input required {...form.register('new_customer_name')} /></label>
        <label className="field field-grow"><span>New Resident Email</span><input type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('new_customer_email')} /></label>
        <label className="field field-grow"><span>New Account # (optional)</span><input {...form.register('new_account_number')} placeholder="Auto-generated if blank" /></label>
      </div>
      <div className="row gap-below">
        <label className="field field-grow"><span>Final Meter Read</span><input type="number" step="0.01" {...form.register('final_read_value')} /></label>
        <label className="field field-grow"><span>Final Read Date</span><input type="date" {...form.register('final_read_date')} /></label>
        <label className="field field-wide"><span>Transfer Notes</span><input {...form.register('notes')} /></label>
      </div>
      {lowerThanLast(account, reading) && (
        <label className="icon-label pad-below">
          <input type="checkbox" {...form.register('meter_replaced')} />
          The meter was replaced or started again from zero (the last reading was {Number(account.last_read_value).toLocaleString()})
        </label>
      )}
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Transferring…' : 'Complete Account Transfer'}</BusyButton>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
      </div>
    </Form>
  );
}
