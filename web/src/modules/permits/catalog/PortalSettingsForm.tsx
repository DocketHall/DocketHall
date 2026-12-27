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

import FormError from '../../../core/FormError.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import type { CatalogAdmin } from './useCatalogAdmin.js';

export default function PortalSettingsForm({ vm }: { vm: CatalogAdmin }) {
  const { savingSettings, handleSaveSettings, settingsError, settings, setSettings, msg } = vm;
  return (
    <div className="card">
      <h2>Public Portal Instructions &amp; Payment Links</h2>
      <form onSubmit={handleSaveSettings}>
        <FormError error={settingsError} />
        <div className="field form-row">
          <label htmlFor="permitcatalogadminpage-general-instructions">General Instructions</label>
          <textarea id="permitcatalogadminpage-general-instructions" name="general_instructions" rows={3} value={settings.general_instructions} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, general_instructions: value })); }} />
        </div>
        <div className="field form-row">
          <label htmlFor="permitcatalogadminpage-required-documents-checklist">Required Documents Checklist</label>
          <textarea id="permitcatalogadminpage-required-documents-checklist" name="required_documents_note" rows={3} value={settings.required_documents_note} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, required_documents_note: value })); }} />
        </div>
        <div className="row form-row">
          <div className="field field-grow">
            <label htmlFor="permitcatalogadminpage-fee-schedule-link-label">Fee Schedule Link Label</label>
            <input id="permitcatalogadminpage-fee-schedule-link-label" name="fee_schedule_label" value={settings.fee_schedule_label} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, fee_schedule_label: value })); }} />
          </div>
          <div className="field field-wide">
            <label htmlFor="permitcatalogadminpage-fee-schedule-url-optional-pd">Fee Schedule URL (optional PDF or webpage)</label>
            <input id="permitcatalogadminpage-fee-schedule-url-optional-pd" name="fee_schedule_url" placeholder="https://..." value={settings.fee_schedule_url} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, fee_schedule_url: value })); }} />
          </div>
        </div>
        <div className="row form-row">
          <div className="field field-wide">
            <label htmlFor="permitcatalogadminpage-payment-instructions">Payment Instructions</label>
            <input id="permitcatalogadminpage-payment-instructions" name="payment_instructions" value={settings.payment_instructions} onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, payment_instructions: value })); }} />
            <small className="muted">While Stripe card payment is on and there is an external payment page, emails leave these out and ask the applicant to sign in and pay by card.</small>
          </div>
          <div className="field field-grow">
            <label htmlFor="permitcatalogadminpage-external-payment-url-optiona">External Payment URL (optional)</label>
            <input id="permitcatalogadminpage-external-payment-url-optiona" name="payment_url"
              placeholder="https://secure.cpteller.com/terminal/portal/?op=..."
              value={settings.payment_url}
              onChange={(e) => { const { value } = e.target; setSettings(s => ({ ...s, payment_url: value })); }}
            />
            <small className="muted">CP Teller / IntelliPay links automatically pre-fill Permit #, applicant info, and flat fees.</small>
          </div>
        </div>
        <BusyButton type="submit" className="btn primary" busy={savingSettings}>{savingSettings ? 'Saving…' : 'Save Portal Settings'}</BusyButton>
        {msg.text && <div className="ok-msg" role="status">{msg.text}</div>}
      </form>
    </div>
  );
}
