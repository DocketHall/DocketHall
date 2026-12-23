/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import LateFeeRules from './LateFeeRules.jsx';
import RateSettings from './RateSettings.jsx';

export default function RatesForm({ vm }) {
  const { handleSaveSettings, settingsSaveError, settings, setSettings, savingSettings, savedSettings } = vm;
  return (
    <form onSubmit={handleSaveSettings} className="page-narrow" style={{ display: 'grid', gap: '1rem' }}>
      <FormError error={settingsSaveError} />
      <h1 style={{ margin: 0 }}>Rates &amp; City Rules</h1>
      <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
        <h2 style={{ margin: 0 }}>Utility Header & Emergency Contacts</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.75rem' }}>
          <label className="field"><span>Utility / City Name</span><input name="utility_name" value={settings.utility_name} onChange={(e) => setSettings({ ...settings, utility_name: e.target.value })} placeholder="e.g. City of Example" /></label>
          <label className="field"><span>Address Line 1</span><input name="utility_address_line1" value={settings.utility_address_line1} onChange={(e) => setSettings({ ...settings, utility_address_line1: e.target.value })} placeholder="100 MAIN STREET" /></label>
          <label className="field"><span>Address Line 2</span><input name="utility_address_line2" value={settings.utility_address_line2} onChange={(e) => setSettings({ ...settings, utility_address_line2: e.target.value })} placeholder="e.g. Example, ST 00000" /></label>
          <label className="field"><span>Billing Questions Phone</span><input name="billing_phone" value={settings.billing_phone} onChange={(e) => setSettings({ ...settings, billing_phone: e.target.value })} placeholder="(555) 010-0100" /></label>
          <label className="field"><span>Water Emergency Phone</span><input name="water_emergency_phone" value={settings.water_emergency_phone} onChange={(e) => setSettings({ ...settings, water_emergency_phone: e.target.value })} placeholder="(555) 010-0101" /></label>
          <label className="field"><span>Sewer Emergency Phone</span><input name="sewer_emergency_phone" value={settings.sewer_emergency_phone} onChange={(e) => setSettings({ ...settings, sewer_emergency_phone: e.target.value })} placeholder="(555) 010-0102" /></label>
        </div>
      </div>

          <RateSettings settings={settings} setSettings={setSettings} />

          <LateFeeRules settings={settings} setSettings={setSettings} />

      <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
        <h2 style={{ margin: 0 }}>Remittance Stub & Statement Notice</h2>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.75rem' }}>
          <label className="field"><span>Checks Payable To</span><input name="payable_to" value={settings.payable_to} onChange={(e) => setSettings({ ...settings, payable_to: e.target.value })} placeholder="e.g. City of Example" /></label>
          <label className="field"><span>Remit To Name</span><input name="remit_to_name" value={settings.remit_to_name} onChange={(e) => setSettings({ ...settings, remit_to_name: e.target.value })} placeholder="e.g. City of Example Utility Billing" /></label>
          <label className="field"><span>Remit Address Line 1</span><input name="remit_to_address_line1" value={settings.remit_to_address_line1} onChange={(e) => setSettings({ ...settings, remit_to_address_line1: e.target.value })} placeholder="P.O. BOX 100" /></label>
          <label className="field"><span>Remit Address Line 2</span><input name="remit_to_address_line2" value={settings.remit_to_address_line2} onChange={(e) => setSettings({ ...settings, remit_to_address_line2: e.target.value })} placeholder="e.g. Example, ST 00000" /></label>
        </div>
        <label className="field">
          <span>Statement Footer Banner</span>
          <input name="promo_notice" value={settings.promo_notice} onChange={(e) => setSettings({ ...settings, promo_notice: e.target.value })} placeholder="Sign up for autopay or pay online through the City Portal." />
        </label>
      </div>

      <div>
        <BusyButton type="submit" className="btn primary" busy={savingSettings || !savedSettings}>
          {savingSettings ? 'Saving…' : 'Save Rates & Statement Settings'}
        </BusyButton>
      </div>
    </form>
  );
}
