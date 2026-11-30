/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import BillingManagePage from '../../core/BillingManagePage.jsx';

const EMPTY_SETTINGS = {
  utility_name: '',
  utility_address_line1: '',
  utility_address_line2: '',
  billing_phone: '',
  water_emergency_phone: '',
  sewer_emergency_phone: '',
  payable_to: '',
  remit_to_name: '',
  remit_to_address_line1: '',
  remit_to_address_line2: '',
  promo_notice: '',
  late_penalty_pct: 5,
  water_rate_per_unit: 0,
  water_unit_divisor: 1000,
  water_min_charge: 0,
  water_tiers: [],
  sewer_rate_per_unit: 0,
  sewer_unit_divisor: 1000,
  sewer_min_charge: 0,
  fixed_charges: [],
  gl_account_code: '4000-UTIL',
};

const EMPTY_ACCOUNT = {
  account_number: '',
  customer_name: '',
  customer_email: '',
  mailing_address_line1: '',
  mailing_address_line2: '',
  service_address: '',
  billing_cycle: '1',
  meter_id: '',
  last_read_date: '',
  last_read_value: 0,
  previous_balance: 0,
};

const EMPTY_BILL = {
  account_id: null,
  account_number: '',
  customer_name: '',
  customer_email: '',
  mailing_address_line1: '',
  mailing_address_line2: '',
  service_address: '',
  billing_cycle: '1',
  billing_date: '',
  due_date: '',
  service_period_from: '',
  service_period_to: '',
  previous_balance: '0.00',
  payments: '0.00',
  adjustments: '0.00',
  meter_id: '',
  prev_date: '',
  cur_date: '',
  prev_read: '0',
  cur_read: '0',
  total_consumption: '',
};

export default function UtilityBillingWorkspace() {
  const showToast = useToast();
  const [section, setSection] = useState('generate');
  const [settings, setSettings] = useState(EMPTY_SETTINGS);
  const [savingSettings, setSavingSettings] = useState(false);

  const [accounts, setAccounts] = useState([]);
  const [acctForm, setAcctForm] = useState(EMPTY_ACCOUNT);
  const [savingAcct, setSavingAcct] = useState(false);

  const [billForm, setBillForm] = useState(EMPTY_BILL);
  const [preview, setPreview] = useState(null);
  const [editableItems, setEditableItems] = useState([]);
  const [generating, setGenerating] = useState(false);
  const [lastBill, setLastBill] = useState(null);

  const loadSettings = useCallback(async () => {
    try {
      const data = await api('/api/utilities/settings');
      setSettings({ ...EMPTY_SETTINGS, ...data });
    } catch (err) {
      showToast(err.message || 'Failed to load utility settings', 'error');
    }
  }, [showToast]);

  const loadAccounts = useCallback(async () => {
    try {
      const data = await api('/api/utilities/accounts');
      setAccounts(Array.isArray(data) ? data : []);
    } catch (err) {
      showToast(err.message || 'Failed to load utility accounts', 'error');
    }
  }, [showToast]);

  useEffect(() => {
    loadSettings();
    loadAccounts();
  }, [loadSettings, loadAccounts]);

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    setSavingSettings(true);
    try {
      const saved = await api('/api/utilities/settings', {
        method: 'PUT',
        body: JSON.stringify({
          ...settings,
          late_penalty_pct: Number(settings.late_penalty_pct || 0),
          water_rate_per_unit: Number(settings.water_rate_per_unit || 0),
          water_unit_divisor: Number(settings.water_unit_divisor || 1000),
          water_min_charge: Number(settings.water_min_charge || 0),
          sewer_rate_per_unit: Number(settings.sewer_rate_per_unit || 0),
          sewer_unit_divisor: Number(settings.sewer_unit_divisor || 1000),
          sewer_min_charge: Number(settings.sewer_min_charge || 0),
          fixed_charges: (settings.fixed_charges || [])
            .filter((fc) => String(fc.label || '').trim())
            .map((fc) => ({ label: String(fc.label).trim(), amount: Number(fc.amount || 0) })),
        }),
      });
      setSettings({ ...EMPTY_SETTINGS, ...saved });
      showToast('Saved utility rates & billing settings', 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to save settings', 'error');
    } finally {
      setSavingSettings(false);
    }
  };

  const handleCreateAccount = async (e) => {
    e.preventDefault();
    setSavingAcct(true);
    try {
      const created = await api('/api/utilities/accounts', {
        method: 'POST',
        body: JSON.stringify({
          ...acctForm,
          last_read_value: Number(acctForm.last_read_value || 0),
          previous_balance: Number(acctForm.previous_balance || 0),
        }),
      });
      showToast(`Created account ${created.account_number}`, 'ok');
      setAcctForm(EMPTY_ACCOUNT);
      await loadAccounts();
    } catch (err) {
      showToast(err.message || 'Failed to create account', 'error');
    } finally {
      setSavingAcct(false);
    }
  };

  const selectAccountForBill = (acct) => {
    setBillForm({
      ...EMPTY_BILL,
      account_id: acct.id,
      account_number: acct.account_number,
      customer_name: acct.customer_name,
      customer_email: acct.customer_email || '',
      mailing_address_line1: acct.mailing_address_line1 || '',
      mailing_address_line2: acct.mailing_address_line2 || '',
      service_address: acct.service_address || '',
      billing_cycle: acct.billing_cycle || '1',
      previous_balance: String(acct.previous_balance ?? 0),
      payments: String(acct.previous_balance ?? 0),
      adjustments: '0.00',
      meter_id: acct.meter_id || '',
      prev_date: acct.last_read_date || '',
      prev_read: String(acct.last_read_value ?? 0),
      cur_read: String(acct.last_read_value ?? 0),
      service_period_from: acct.last_read_date || '',
    });
    setPreview(null);
    setEditableItems([]);
  };

  const computedMeterConsumption = Math.max(
    0,
    Number(billForm.cur_read || 0) - Number(billForm.prev_read || 0)
  );
  const effectiveConsumption =
    billForm.total_consumption !== '' && billForm.total_consumption != null
      ? Number(billForm.total_consumption || 0)
      : computedMeterConsumption;

  const handleCalculatePreview = async () => {
    try {
      const res = await api('/api/utilities/calculate', {
        method: 'POST',
        body: JSON.stringify({
          water_consumption: effectiveConsumption,
          previous_balance: Number(billForm.previous_balance || 0),
          payments: Number(billForm.payments || 0),
          adjustments: Number(billForm.adjustments || 0),
        }),
      });
      setPreview(res);
      setEditableItems(res.line_items || []);
    } catch (err) {
      showToast(err.message || 'Failed to calculate charges', 'error');
    }
  };

  const handleGenerateBill = async (e) => {
    e.preventDefault();
    setGenerating(true);
    try {
      const created = await api('/api/utilities/generate-bill', {
        method: 'POST',
        body: JSON.stringify({
          account_id: billForm.account_id,
          account_number: billForm.account_number,
          customer_name: billForm.customer_name,
          customer_email: billForm.customer_email,
          mailing_address_line1: billForm.mailing_address_line1,
          mailing_address_line2: billForm.mailing_address_line2,
          service_address: billForm.service_address,
          billing_cycle: billForm.billing_cycle,
          billing_date: billForm.billing_date,
          due_date: billForm.due_date,
          service_period_from: billForm.service_period_from,
          service_period_to: billForm.service_period_to,
          previous_balance: Number(billForm.previous_balance || 0),
          payments: Number(billForm.payments || 0),
          adjustments: Number(billForm.adjustments || 0),
          meter_readings: billForm.meter_id
            ? [
                {
                  meter_id: billForm.meter_id,
                  prev_date: billForm.prev_date || billForm.service_period_from,
                  cur_date: billForm.cur_date || billForm.service_period_to,
                  prev_read: Number(billForm.prev_read || 0),
                  cur_read: Number(billForm.cur_read || 0),
                  consumption: computedMeterConsumption,
                },
              ]
            : [],
          total_consumption: effectiveConsumption,
          line_items_override: editableItems.length ? editableItems : null,
        }),
      });
      setLastBill(created);
      showToast(`Generated utility statement ${created.reference_number} (${created.amount_due})`, 'ok');
      await loadAccounts();
    } catch (err) {
      showToast(err.message || 'Failed to generate bill', 'error');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', borderBottom: '1px solid #e2e8f0', paddingBottom: '.65rem' }}>
        <button
          type="button"
          className={`btn btn-sm ${section === 'generate' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setSection('generate')}
        >
          Accounts & Generate Bill
        </button>
        <button
          type="button"
          className={`btn btn-sm ${section === 'rates' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setSection('rates')}
        >
          Rates & Statement Settings
        </button>
        <button
          type="button"
          className={`btn btn-sm ${section === 'ledger' ? 'btn-primary' : 'btn-secondary'}`}
          onClick={() => setSection('ledger')}
        >
          Bills Ledger & Payments
        </button>
      </div>

      {section === 'ledger' && (
        <BillingManagePage
          fixedBillType="utility"
          pageTitle="Utility Billing & Accounts"
          pageSubtitle="Manage water, sewer, and trash utility statements, batch CSV cycles, late fees, and online payments."
        />
      )}

      {section === 'rates' && (
        <form onSubmit={handleSaveSettings} style={{ display: 'grid', gap: '1rem', maxWidth: '860px' }}>
          <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
            <h3 style={{ margin: 0 }}>Utility Header & Emergency Contacts</h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.75rem' }}>
              <label className="field"><span>Utility / City Name</span><input value={settings.utility_name} onChange={(e) => setSettings({ ...settings, utility_name: e.target.value })} placeholder="CITY OF BIRCHWOOD VILLAGE" /></label>
              <label className="field"><span>Address Line 1</span><input value={settings.utility_address_line1} onChange={(e) => setSettings({ ...settings, utility_address_line1: e.target.value })} placeholder="207 BIRCHWOOD AVENUE" /></label>
              <label className="field"><span>Address Line 2</span><input value={settings.utility_address_line2} onChange={(e) => setSettings({ ...settings, utility_address_line2: e.target.value })} placeholder="BIRCHWOOD, MN 55110" /></label>
              <label className="field"><span>Billing Questions Phone</span><input value={settings.billing_phone} onChange={(e) => setSettings({ ...settings, billing_phone: e.target.value })} placeholder="(612) 782-3318" /></label>
              <label className="field"><span>Water Emergency Phone</span><input value={settings.water_emergency_phone} onChange={(e) => setSettings({ ...settings, water_emergency_phone: e.target.value })} placeholder="(651) 426-9386" /></label>
              <label className="field"><span>Sewer Emergency Phone</span><input value={settings.sewer_emergency_phone} onChange={(e) => setSettings({ ...settings, sewer_emergency_phone: e.target.value })} placeholder="(651) 755-9828" /></label>
            </div>
          </div>

          <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
            <h3 style={{ margin: 0 }}>Water & Sewer Rates</h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.75rem' }}>
              <label className="field"><span>Water Rate ($ per divisor)</span><input type="number" step="0.0001" value={settings.water_rate_per_unit} onChange={(e) => setSettings({ ...settings, water_rate_per_unit: e.target.value })} /></label>
              <label className="field"><span>Water Unit Divisor</span><input type="number" step="1" value={settings.water_unit_divisor} onChange={(e) => setSettings({ ...settings, water_unit_divisor: e.target.value })} /></label>
              <label className="field"><span>Water Minimum Charge ($)</span><input type="number" step="0.01" value={settings.water_min_charge} onChange={(e) => setSettings({ ...settings, water_min_charge: e.target.value })} /></label>
              <label className="field"><span>Sewer Rate ($ per divisor)</span><input type="number" step="0.0001" value={settings.sewer_rate_per_unit} onChange={(e) => setSettings({ ...settings, sewer_rate_per_unit: e.target.value })} /></label>
              <label className="field"><span>Sewer Unit Divisor</span><input type="number" step="1" value={settings.sewer_unit_divisor} onChange={(e) => setSettings({ ...settings, sewer_unit_divisor: e.target.value })} /></label>
              <label className="field"><span>Sewer Min Charge ($)</span><input type="number" step="0.01" value={settings.sewer_min_charge} onChange={(e) => setSettings({ ...settings, sewer_min_charge: e.target.value })} /></label>
              <label className="field"><span>Late Penalty (%)</span><input type="number" step="0.1" value={settings.late_penalty_pct} onChange={(e) => setSettings({ ...settings, late_penalty_pct: e.target.value })} /></label>
              <label className="field"><span>Default GL Account</span><input value={settings.gl_account_code} onChange={(e) => setSettings({ ...settings, gl_account_code: e.target.value })} /></label>
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '.4rem' }}>
                <strong>Fixed Charges & Surcharges</strong>
                <button
                  type="button"
                  className="btn btn-sm btn-secondary"
                  onClick={() => setSettings({ ...settings, fixed_charges: [...(settings.fixed_charges || []), { label: '', amount: 0 }] })}
                >
                  + Add Charge
                </button>
              </div>
              {(settings.fixed_charges || []).map((fc, idx) => (
                <div key={idx} style={{ display: 'flex', gap: '.5rem', marginBottom: '.4rem' }}>
                  <input
                    style={{ flex: 2 }}
                    placeholder="Charge Description (e.g. STATE SURCHARGE)"
                    value={fc.label}
                    onChange={(e) => {
                      const next = [...settings.fixed_charges];
                      next[idx] = { ...next[idx], label: e.target.value };
                      setSettings({ ...settings, fixed_charges: next });
                    }}
                  />
                  <input
                    style={{ flex: 1 }}
                    type="number"
                    step="0.01"
                    placeholder="Amount"
                    value={fc.amount}
                    onChange={(e) => {
                      const next = [...settings.fixed_charges];
                      next[idx] = { ...next[idx], amount: e.target.value };
                      setSettings({ ...settings, fixed_charges: next });
                    }}
                  />
                  <button
                    type="button"
                    className="btn btn-sm btn-secondary"
                    onClick={() => setSettings({ ...settings, fixed_charges: settings.fixed_charges.filter((_, i) => i !== idx) })}
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
            <h3 style={{ margin: 0 }}>Remittance Stub & Promotional Notice</h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.75rem' }}>
              <label className="field"><span>Checks Payable To</span><input value={settings.payable_to} onChange={(e) => setSettings({ ...settings, payable_to: e.target.value })} placeholder="CITY OF BIRCHWOOD VILLAGE" /></label>
              <label className="field"><span>Remit To Name</span><input value={settings.remit_to_name} onChange={(e) => setSettings({ ...settings, remit_to_name: e.target.value })} placeholder="CITY OF ST. ANTHONY" /></label>
              <label className="field"><span>Remit Address Line 1</span><input value={settings.remit_to_address_line1} onChange={(e) => setSettings({ ...settings, remit_to_address_line1: e.target.value })} placeholder="3301 SILVER LAKE RD., NE" /></label>
              <label className="field"><span>Remit Address Line 2</span><input value={settings.remit_to_address_line2} onChange={(e) => setSettings({ ...settings, remit_to_address_line2: e.target.value })} placeholder="ST. ANTHONY, MN 55418" /></label>
            </div>
            <label className="field">
              <span>Statement Footer Banner</span>
              <input value={settings.promo_notice} onChange={(e) => setSettings({ ...settings, promo_notice: e.target.value })} placeholder="NEW!!! $3.00 CREDIT FOR DIRECT WITHDRAWAL ACCOUNTS! CONTACT 612-782-3301 TO SIGN UP" />
            </label>
          </div>

          <div>
            <button type="submit" className="btn btn-primary" disabled={savingSettings}>
              {savingSettings ? 'Saving…' : 'Save Rates & Statement Settings'}
            </button>
          </div>
        </form>
      )}

      {section === 'generate' && (
        <div style={{ display: 'grid', gap: '1.25rem' }}>
          <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
            <h3 style={{ margin: 0 }}>Utility Accounts</h3>
            {accounts.length > 0 && (
              <div style={{ overflowX: 'auto' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Account #</th>
                      <th>Customer</th>
                      <th>Service Address</th>
                      <th>Meter ID</th>
                      <th>Last Read</th>
                      <th>Prev Balance</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {accounts.map((a) => (
                      <tr key={a.id}>
                        <td><strong>{a.account_number}</strong></td>
                        <td>{a.customer_name}</td>
                        <td>{a.service_address}</td>
                        <td>{a.meter_id || '—'}</td>
                        <td>{a.last_read_value} ({a.last_read_date || '—'})</td>
                        <td>${Number(a.previous_balance || 0).toFixed(2)}</td>
                        <td>
                          <button type="button" className="btn btn-sm btn-primary" onClick={() => selectAccountForBill(a)}>
                            Bill This Account
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <details>
              <summary style={{ cursor: 'pointer', fontWeight: 600 }}>+ Add Utility Account</summary>
              <form onSubmit={handleCreateAccount} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '.65rem', marginTop: '.75rem' }}>
                <label className="field"><span>Account Number *</span><input required value={acctForm.account_number} onChange={(e) => setAcctForm({ ...acctForm, account_number: e.target.value })} placeholder="8192-01" /></label>
                <label className="field"><span>Customer Name *</span><input required value={acctForm.customer_name} onChange={(e) => setAcctForm({ ...acctForm, customer_name: e.target.value })} placeholder="RYAN HANKINS" /></label>
                <label className="field"><span>Customer Email</span><input value={acctForm.customer_email} onChange={(e) => setAcctForm({ ...acctForm, customer_email: e.target.value })} /></label>
                <label className="field"><span>Mailing Address 1</span><input value={acctForm.mailing_address_line1} onChange={(e) => setAcctForm({ ...acctForm, mailing_address_line1: e.target.value })} placeholder="183 WILDWOOD AVE" /></label>
                <label className="field"><span>Mailing Address 2</span><input value={acctForm.mailing_address_line2} onChange={(e) => setAcctForm({ ...acctForm, mailing_address_line2: e.target.value })} placeholder="BIRCHWOOD MN 55110" /></label>
                <label className="field"><span>Service Address</span><input value={acctForm.service_address} onChange={(e) => setAcctForm({ ...acctForm, service_address: e.target.value })} placeholder="183 WILDWOOD AVE" /></label>
                <label className="field"><span>Billing Cycle</span><input value={acctForm.billing_cycle} onChange={(e) => setAcctForm({ ...acctForm, billing_cycle: e.target.value })} /></label>
                <label className="field"><span>Meter ID</span><input value={acctForm.meter_id} onChange={(e) => setAcctForm({ ...acctForm, meter_id: e.target.value })} placeholder="79489070" /></label>
                <label className="field"><span>Last Read Date</span><input value={acctForm.last_read_date} onChange={(e) => setAcctForm({ ...acctForm, last_read_date: e.target.value })} placeholder="08/16/2026" /></label>
                <label className="field"><span>Last Read Value</span><input type="number" value={acctForm.last_read_value} onChange={(e) => setAcctForm({ ...acctForm, last_read_value: e.target.value })} /></label>
                <label className="field"><span>Previous Balance ($)</span><input type="number" step="0.01" value={acctForm.previous_balance} onChange={(e) => setAcctForm({ ...acctForm, previous_balance: e.target.value })} /></label>
                <div style={{ display: 'flex', alignItems: 'flex-end' }}>
                  <button type="submit" className="btn btn-primary" disabled={savingAcct}>{savingAcct ? 'Saving…' : 'Save Account'}</button>
                </div>
              </form>
            </details>
          </div>

          <form onSubmit={handleGenerateBill} className="card" style={{ padding: '1rem', display: 'grid', gap: '.85rem' }}>
            <h3 style={{ margin: 0 }}>Generate Utility Bill Statement</h3>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '.65rem' }}>
              <label className="field"><span>Account Number *</span><input required value={billForm.account_number} onChange={(e) => setBillForm({ ...billForm, account_number: e.target.value })} placeholder="8192-01" /></label>
              <label className="field"><span>Customer Name *</span><input required value={billForm.customer_name} onChange={(e) => setBillForm({ ...billForm, customer_name: e.target.value })} placeholder="RYAN HANKINS" /></label>
              <label className="field"><span>Mailing Address 1</span><input value={billForm.mailing_address_line1} onChange={(e) => setBillForm({ ...billForm, mailing_address_line1: e.target.value })} /></label>
              <label className="field"><span>Mailing Address 2</span><input value={billForm.mailing_address_line2} onChange={(e) => setBillForm({ ...billForm, mailing_address_line2: e.target.value })} /></label>
              <label className="field"><span>Service Address</span><input value={billForm.service_address} onChange={(e) => setBillForm({ ...billForm, service_address: e.target.value })} /></label>
              <label className="field"><span>Billing Cycle</span><input value={billForm.billing_cycle} onChange={(e) => setBillForm({ ...billForm, billing_cycle: e.target.value })} /></label>
              <label className="field"><span>Billing Date</span><input value={billForm.billing_date} onChange={(e) => setBillForm({ ...billForm, billing_date: e.target.value })} placeholder="11/19/2026" /></label>
              <label className="field"><span>Due Date</span><input value={billForm.due_date} onChange={(e) => setBillForm({ ...billForm, due_date: e.target.value })} placeholder="01/05/2027" /></label>
              <label className="field"><span>Service Period From</span><input value={billForm.service_period_from} onChange={(e) => setBillForm({ ...billForm, service_period_from: e.target.value })} placeholder="08/16/2026" /></label>
              <label className="field"><span>Service Period To</span><input value={billForm.service_period_to} onChange={(e) => setBillForm({ ...billForm, service_period_to: e.target.value })} placeholder="11/16/2026" /></label>
              <label className="field"><span>Previous Balance ($)</span><input type="number" step="0.01" value={billForm.previous_balance} onChange={(e) => setBillForm({ ...billForm, previous_balance: e.target.value })} /></label>
              <label className="field"><span>Payments ($)</span><input type="number" step="0.01" value={billForm.payments} onChange={(e) => setBillForm({ ...billForm, payments: e.target.value })} /></label>
              <label className="field"><span>Adjustments ($)</span><input type="number" step="0.01" value={billForm.adjustments} onChange={(e) => setBillForm({ ...billForm, adjustments: e.target.value })} /></label>
              <label className="field"><span>Meter ID</span><input value={billForm.meter_id} onChange={(e) => setBillForm({ ...billForm, meter_id: e.target.value })} placeholder="79489070" /></label>
              <label className="field"><span>Prev Read</span><input type="number" value={billForm.prev_read} onChange={(e) => setBillForm({ ...billForm, prev_read: e.target.value })} /></label>
              <label className="field"><span>Cur Read</span><input type="number" value={billForm.cur_read} onChange={(e) => setBillForm({ ...billForm, cur_read: e.target.value })} /></label>
              <label className="field"><span>Total Consumption (optional override)</span><input type="number" value={billForm.total_consumption} onChange={(e) => setBillForm({ ...billForm, total_consumption: e.target.value })} placeholder={String(computedMeterConsumption)} /></label>
            </div>

            <div style={{ display: 'flex', gap: '.65rem', flexWrap: 'wrap' }}>
              <button type="button" className="btn btn-secondary" onClick={handleCalculatePreview}>
                Calculate Charges Preview
              </button>
              <button type="submit" className="btn btn-primary" disabled={generating}>
                {generating ? 'Generating…' : 'Generate Statement & Save Bill'}
              </button>
              {lastBill && (
                <a
                  className="btn btn-secondary"
                  href={`/api/payments/bills/${lastBill.id}/receipt.pdf`}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open Statement PDF ({lastBill.reference_number})
                </a>
              )}
            </div>

            {preview && (
              <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '.75rem' }}>
                <strong>Calculated Charges Preview (Total Due: {preview.total_due_display})</strong>
                <div style={{ display: 'grid', gap: '.35rem', marginTop: '.5rem' }}>
                  {editableItems.map((it, idx) => (
                    <div key={idx} style={{ display: 'flex', gap: '.5rem', alignItems: 'center' }}>
                      <input
                        style={{ flex: 2 }}
                        value={it.label}
                        onChange={(e) => {
                          const next = [...editableItems];
                          next[idx] = { ...next[idx], label: e.target.value };
                          setEditableItems(next);
                        }}
                      />
                      <input
                        style={{ flex: 1 }}
                        value={it.amount}
                        onChange={(e) => {
                          const next = [...editableItems];
                          next[idx] = { ...next[idx], amount: e.target.value };
                          setEditableItems(next);
                        }}
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </form>
        </div>
      )}
    </div>
  );
}
