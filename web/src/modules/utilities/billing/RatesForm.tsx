/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import BusyButton from '../../../core/BusyButton.jsx';
import { api } from '../../../core/api.js';
import Form from '../../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { changedFields } from '../../../core/formFields.js';
import { validationError } from '../../../core/http.js';
import { useToast } from '../../../core/toast.jsx';
import LateFeeRules from './LateFeeRules.jsx';
import RateSettings from './RateSettings.jsx';
import { EMPTY_SETTINGS, formToSettings, outsideRateErrors, settingsPayload, settingsToForm } from './constants.js';
import type { UtilitySettings } from '../types.js';
import type { UtilitySettingsOut } from '../../../core/apiTypes/index.js';

/** `saved` is null until the rates are known. Nothing can be saved before that, and what was typed over the blanks goes. */
export default function RatesForm({ saved, onSaved }: { saved: UtilitySettings | null; onSaved: (now: UtilitySettingsOut) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: settingsToForm(saved ?? EMPTY_SETTINGS),
    record: saved ? 'saved' : null,
    guarded: Boolean(saved),
    send: async (values, { opened }) => {
      if (!saved) return NOT_SENT;
      try {
        return await api<UtilitySettingsOut>('/api/utilities/settings', {
          method: 'PUT',
          body: JSON.stringify(changedFields(settingsPayload(formToSettings(values)), settingsPayload(formToSettings(opened)))),
          opened: saved,
        });
      } catch (err) {
        const { detail } = (err || {}) as { detail?: unknown };
        throw Array.isArray(detail) ? validationError(outsideRateErrors(detail)) : err;
      }
    },
    done: (now) => {
      onSaved(now);
      showToast('Saved utility rates & statement settings', 'ok');
    },
  });
  return (
    <Form of={form} className="page-narrow stack-lg">
      <h1 className="flush">Rates &amp; City Rules</h1>
      <div className="card stack">
        <h2 className="card-title">Utility Header & Emergency Contacts</h2>
        <div className="card-grid">
          <label className="field"><span>Utility / City Name</span><input {...form.register('utility_name')} placeholder="e.g. City of Example" /></label>
          <label className="field"><span>Address Line 1</span><input {...form.register('utility_address_line1')} placeholder="100 MAIN STREET" /></label>
          <label className="field"><span>Address Line 2</span><input {...form.register('utility_address_line2')} placeholder="e.g. Example, ST 00000" /></label>
          <label className="field"><span>Billing Questions Phone</span><input {...form.register('billing_phone')} placeholder="(555) 010-0100" /></label>
          <label className="field"><span>Water Emergency Phone</span><input {...form.register('water_emergency_phone')} placeholder="(555) 010-0101" /></label>
          <label className="field"><span>Sewer Emergency Phone</span><input {...form.register('sewer_emergency_phone')} placeholder="(555) 010-0102" /></label>
        </div>
      </div>

      <RateSettings form={form} />

      <LateFeeRules form={form} />

      <div className="card stack">
        <h2 className="card-title">Remittance Stub & Statement Notice</h2>
        <div className="card-grid">
          <label className="field"><span>Checks Payable To</span><input {...form.register('payable_to')} placeholder="e.g. City of Example" /></label>
          <label className="field"><span>Remit To Name</span><input {...form.register('remit_to_name')} placeholder="e.g. City of Example Utility Billing" /></label>
          <label className="field"><span>Remit Address Line 1</span><input {...form.register('remit_to_address_line1')} placeholder="P.O. BOX 100" /></label>
          <label className="field"><span>Remit Address Line 2</span><input {...form.register('remit_to_address_line2')} placeholder="e.g. Example, ST 00000" /></label>
        </div>
        <label className="field">
          <span>Statement Footer Banner</span>
          <input {...form.register('promo_notice')} placeholder="Pay online through the City Portal." />
        </label>
      </div>

      <div>
        <BusyButton type="submit" className="btn primary" busy={form.busy || !saved}>
          {form.busy ? 'Saving…' : 'Save Rates & Statement Settings'}
        </BusyButton>
      </div>
    </Form>
  );
}
