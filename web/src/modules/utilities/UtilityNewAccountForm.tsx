/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React from 'react';
import RequiredMark from '../../core/RequiredMark.jsx';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { EMAIL_LENGTH } from '../../core/contactLimits.js';
import type { UtilityAccountOut } from '../../core/apiTypes/index.js';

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
  outside_city: 'false',
};

/** Opens a utility account. It stays mounted while closed, so what was typed is still there. */
export default function UtilityNewAccountForm({ open, setShowNew }: {
  open: boolean;
  setShowNew: (open: boolean) => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: EMPTY_ACCT,
    blankAfter: true,
    send: ({ last_read_value, outside_city, ...values }) => api<UtilityAccountOut>('/api/utilities/accounts', {
      method: 'POST',
      body: JSON.stringify({ ...values, last_read_value: Number(last_read_value || 0), outside_city: outside_city === 'true' }),
    }),
    done: async () => {
      showToast('Utility account created', 'ok');
      setShowNew(false);
      await refresh('/api/utilities');
    },
  });

  if (!open) return null;
  return (
    <Form of={form} className="surface gap-below boxed-pad">
      <div className="row gap-below-sm">
        <label className="field field-grow"><span>Account #<RequiredMark /></span><input required {...form.register('account_number')} placeholder="e.g. 1042-01" /></label>
        <label className="field field-grow"><span>Customer / Resident Name<RequiredMark /></span><input required {...form.register('customer_name')} /></label>
        <label className="field field-grow"><span>Email</span><input type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('customer_email')} /></label>
      </div>
      <div className="row gap-below-sm">
        <label className="field field-wide"><span>Service Address<RequiredMark /></span><input required {...form.register('service_address')} /></label>
        <label className="field field-grow"><span>Water Meter ID</span><input {...form.register('meter_id')} /></label>
        <label className="field field-grow"><span>Parcel ID</span><input {...form.register('parcel_id')} /></label>
        <label className="field field-grow"><span>Starting Meter Read</span><input type="number" step="0.01" {...form.register('last_read_value')} /></label>
      </div>
      <Field label="Service Location" className="form-block" hint="Accounts outside the city are billed at the outside rates.">
        <select {...form.register('outside_city')}>
          <option value="false">Inside the city</option>
          <option value="true">Outside the city</option>
        </select>
      </Field>
      <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Creating…' : 'Create Account'}</BusyButton>
    </Form>
  );
}
