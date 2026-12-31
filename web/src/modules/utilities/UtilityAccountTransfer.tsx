/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useState } from 'react';
import RequiredMark from '../../core/RequiredMark.jsx';
import { api, formatMoney } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import type { FormEvent } from 'react';
import type { UtilityAccount } from './types.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';
import type { AccountTransferOut } from '../../core/apiTypes/index.js';

const lowerThanLast = (account: UtilityAccount, reading: string) => reading !== '' && Number(reading) < Number(account.last_read_value || 0);

/** The handover of one account's meter to a new resident. */
export function useAccountTransfer() {
  const showToast = useToast();
  const [transferSource, setTransferSource] = useState<UtilityAccount | null>(null);
  const [transferForm, setTransferForm] = useState({
    new_customer_name: '',
    new_customer_email: '',
    new_account_number: '',
    final_read_value: '',
    final_read_date: '',
    meter_replaced: false,
    notes: '',
  });
  const [transferring, setTransferring] = useState(false);

  const [transferError, setTransferError] = useState<unknown>(null);
  const handleTransfer = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setTransferError(null);
    if (!transferSource) return;
    setTransferring(true);
    try {
      const res = await api<AccountTransferOut>(`/api/utilities/accounts/${transferSource.id}/transfer`, {
        method: 'POST',
        body: JSON.stringify({
          new_customer_name: transferForm.new_customer_name.trim(),
          new_customer_email: transferForm.new_customer_email.trim(),
          new_account_number: transferForm.new_account_number.trim(),
          final_read_value: transferForm.final_read_value !== '' ? Number(transferForm.final_read_value) : null,
          final_read_date: transferForm.final_read_date.trim(),
          meter_replaced: lowerThanLast(transferSource, transferForm.final_read_value) && transferForm.meter_replaced,
          notes: transferForm.notes.trim(),
        }),
      });
      showToast(`Transferred meter to ${res.new_account.account_number}`, 'ok');
      setTransferSource(null);
      await refresh('/api/utilities');
    } catch (err) {
      setTransferError(err);
    } finally {
      setTransferring(false);
    }
  };

  const openTransfer = (a: UtilityAccount) => {
    setTransferSource(a);
    setTransferForm({
      new_customer_name: '',
      new_customer_email: '',
      new_account_number: '',
      final_read_value: String(a.last_read_value ?? ''),
      final_read_date: '',
      meter_replaced: false,
      notes: '',
    });
  };

  return { transferSource, setTransferSource, transferForm, setTransferForm, transferring, transferError, openTransfer, handleTransfer };
}

export default function UtilityTransferForm({ transfer }: { transfer: ReturnType<typeof useAccountTransfer> }) {
  // UtilityAccountsTab shows this form only while an account is being transferred.
  const transferSource = transfer.transferSource!;
  const { setTransferSource, transferForm, setTransferForm, transferring, transferError, handleTransfer } = transfer;
  return (
    <form onSubmit={handleTransfer} className="card box-info">
      <FormError error={transferError} fields={{ final_read_value: 'transfer-final-read' }} />
      <h2>
        Transfer Service: {transferSource.service_address || transferSource.account_number} (Meter {transferSource.meter_id || '—'})
      </h2>
      <p className="muted small-text">
        Closes outgoing account <code>{transferSource.account_number}</code> ({transferSource.customer_name}, balance {formatMoney(Number(transferSource.previous_balance || 0))}) and opens a new active account for the incoming resident.
      </p>
      <div className="row gap-below-sm">
        <label className="field field-grow"><span>New Resident Name<RequiredMark /></span><input name="new_customer_name" required value={transferForm.new_customer_name} onChange={(e) => setTransferForm({ ...transferForm, new_customer_name: e.target.value })} /></label>
        <label className="field field-grow"><span>New Resident Email</span><input name="new_customer_email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" value={transferForm.new_customer_email} onChange={(e) => setTransferForm({ ...transferForm, new_customer_email: e.target.value })} /></label>
        <label className="field field-grow"><span>New Account # (optional)</span><input name="new_account_number" value={transferForm.new_account_number} onChange={(e) => setTransferForm({ ...transferForm, new_account_number: e.target.value })} placeholder="Auto-generated if blank" /></label>
      </div>
      <div className="row gap-below">
        <label className="field field-grow"><span>Final Meter Read</span><input id="transfer-final-read" name="final_read_value" type="number" step="0.01" value={transferForm.final_read_value} onChange={(e) => setTransferForm({ ...transferForm, final_read_value: e.target.value })} /></label>
        <label className="field field-grow"><span>Final Read Date</span><input name="final_read_date" type="date" value={transferForm.final_read_date} onChange={(e) => setTransferForm({ ...transferForm, final_read_date: e.target.value })} /></label>
        <label className="field field-wide"><span>Transfer Notes</span><input name="notes" value={transferForm.notes} onChange={(e) => setTransferForm({ ...transferForm, notes: e.target.value })} /></label>
      </div>
      {lowerThanLast(transferSource, transferForm.final_read_value) && (
        <label className="icon-label pad-below">
          <input type="checkbox" checked={transferForm.meter_replaced} onChange={(e) => setTransferForm({ ...transferForm, meter_replaced: e.target.checked })} />
          The meter was replaced or started again from zero (the last reading was {Number(transferSource.last_read_value).toLocaleString()})
        </label>
      )}
      <div className="actions">
        <BusyButton type="submit" className="btn primary" busy={transferring}>{transferring ? 'Transferring…' : 'Complete Account Transfer'}</BusyButton>
        <button type="button" className="btn" onClick={() => setTransferSource(null)}>Cancel</button>
      </div>
    </form>
  );
}
