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
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { PortalSettingsOut } from '../../../core/apiTypes/index.js';

const SAVED_TEXT = 'Portal settings saved.';

const asSent = <T extends { outside_agencies: string }>(values: T) => ({
  ...values,
  outside_agencies: values.outside_agencies.split(/\r?\n/).map((name) => name.trim()).filter(Boolean),
});

export default function PortalSettingsForm({ settings, onSaved }: { settings: PortalSettingsOut; onSaved: (settings: PortalSettingsOut) => void }) {
  const showToast = useToast();
  const [saved, setSaved] = useState(false);
  const form = useAppForm({
    // The request replaces every setting, so the fee brackets go with it.
    values: { ...settings, outside_agencies: (settings.outside_agencies || []).join('\n') },
    send: (values, { opened }) => {
      setSaved(false);
      return api<PortalSettingsOut>('/api/permits/admin/settings', { method: 'PUT', body: JSON.stringify(asSent(values)), opened: asSent(opened) });
    },
    done: (updated) => {
      onSaved(updated);
      setSaved(true);
      showToast(SAVED_TEXT, 'ok');
    },
  });
  return (
    <div className="card">
      <h2>Public Portal Instructions &amp; Payment Links</h2>
      <Form of={form}>
        <div className="field form-row">
          <label htmlFor="permitcatalogadminpage-general-instructions">General Instructions</label>
          <textarea id="permitcatalogadminpage-general-instructions" rows={3} {...form.register('general_instructions')} />
        </div>
        <div className="field form-row">
          <label htmlFor="permitcatalogadminpage-required-documents-checklist">Required Documents Checklist</label>
          <textarea id="permitcatalogadminpage-required-documents-checklist" rows={3} {...form.register('required_documents_note')} />
        </div>
        <div className="field form-row">
          <label htmlFor="outside_agencies">Other Agencies That Approve Permits</label>
          <textarea id="outside_agencies" rows={3} aria-describedby="outside-agencies-hint" {...form.register('outside_agencies')} />
          <small id="outside-agencies-hint" className="muted">One on each line, such as a watershed district. Staff choose from these on a permit, and can type another.</small>
        </div>
        <div className="row form-row">
          <div className="field field-grow">
            <label htmlFor="permitcatalogadminpage-fee-schedule-link-label">Fee Schedule Link Label</label>
            <input id="permitcatalogadminpage-fee-schedule-link-label" {...form.register('fee_schedule_label')} />
          </div>
          <div className="field field-wide">
            <label htmlFor="permitcatalogadminpage-fee-schedule-url-optional-pd">Fee Schedule URL (optional PDF or webpage)</label>
            <input id="permitcatalogadminpage-fee-schedule-url-optional-pd" placeholder="https://..." {...form.register('fee_schedule_url')} />
          </div>
        </div>
        <div className="row form-row">
          <div className="field field-wide">
            <label htmlFor="permitcatalogadminpage-payment-instructions">Payment Instructions</label>
            <input id="permitcatalogadminpage-payment-instructions" {...form.register('payment_instructions')} />
            <small className="muted">While Stripe card payment is on and there is an external payment page, emails leave these out and ask the applicant to sign in and pay by card.</small>
          </div>
          <div className="field field-grow">
            <label htmlFor="permitcatalogadminpage-external-payment-url-optiona">External Payment URL (optional)</label>
            <input id="permitcatalogadminpage-external-payment-url-optiona"
              placeholder="https://secure.cpteller.com/terminal/portal/?op=..."
              {...form.register('payment_url')}
            />
            <small className="muted">CP Teller / IntelliPay links automatically pre-fill Permit #, applicant info, and flat fees.</small>
          </div>
        </div>
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Portal Settings'}</BusyButton>
        {saved && <div className="ok-msg" role="status">{SAVED_TEXT}</div>}
      </Form>
    </div>
  );
}
