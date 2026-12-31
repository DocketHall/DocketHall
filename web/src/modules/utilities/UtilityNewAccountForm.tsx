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
import type { FormEvent } from 'react';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';

const EMPTY_ACCT = {
  account_number: '',
  customer_name: '',
  customer_email: '',
  service_address: '',
  parcel_id: '',
  meter_id: '',
  mailing_address_line1: '',
  mailing_city: '',
  mailing_state: '',
  mailing_zip: '',
  last_read_value: '0',
  outside_city: false,
};

/** Opens a utility account. It stays mounted while closed, so what was typed is still there. */
export default function UtilityNewAccountForm({ open, setShowNew }: {
  open: boolean;
  setShowNew: (open: boolean) => void;
}) {
  const showToast = useToast();
  const [form, setForm] = useState(EMPTY_ACCT);
  const [saving, setSaving] = useState(false);

  const [createError, setCreateError] = useState<unknown>(null);
  const handleCreate = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setCreateError(null);
    setSaving(true);
    try {
      await api('/api/utilities/accounts', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          last_read_value: Number(form.last_read_value || 0),
        }),
      });
      showToast('Utility account created', 'ok');
      setForm(EMPTY_ACCT);
      setShowNew(false);
      await refresh('/api/utilities');
    } catch (err) {
      setCreateError(err);
    } finally {
      setSaving(false);
    }
  };

  if (!open) return null;
  return (
    <form onSubmit={handleCreate} className="surface gap-below boxed-pad">
      <FormError error={createError} />
      <div className="row gap-below-sm">
        <label className="field field-grow"><span>Account #<RequiredMark /></span><input name="account_number" required value={form.account_number} onChange={(e) => setForm({ ...form, account_number: e.target.value })} placeholder="e.g. 1042-01" /></label>
        <label className="field field-grow"><span>Customer / Resident Name<RequiredMark /></span><input name="customer_name" required value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} /></label>
        <label className="field field-grow"><span>Email</span><input name="customer_email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" value={form.customer_email} onChange={(e) => setForm({ ...form, customer_email: e.target.value })} /></label>
      </div>
      <div className="row gap-below-sm">
        <label className="field field-wide"><span>Service Address<RequiredMark /></span><input name="service_address" required value={form.service_address} onChange={(e) => setForm({ ...form, service_address: e.target.value })} /></label>
        <label className="field field-grow"><span>Water Meter ID</span><input name="meter_id" value={form.meter_id} onChange={(e) => setForm({ ...form, meter_id: e.target.value })} /></label>
        <label className="field field-grow"><span>Parcel ID</span><input name="parcel_id" value={form.parcel_id} onChange={(e) => setForm({ ...form, parcel_id: e.target.value })} /></label>
        <label className="field field-grow"><span>Starting Meter Read</span><input name="last_read_value" type="number" step="0.01" value={form.last_read_value} onChange={(e) => setForm({ ...form, last_read_value: e.target.value })} /></label>
      </div>
      <Field label="Service Location" className="form-block" hint="Accounts outside the city are billed at the outside rates.">
        <select name="outside_city" value={String(form.outside_city)} onChange={(e) => setForm({ ...form, outside_city: e.target.value === 'true' })}>
          <option value="false">Inside the city</option>
          <option value="true">Outside the city</option>
        </select>
      </Field>
      <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Creating…' : 'Create Account'}</BusyButton>
    </form>
  );
}
