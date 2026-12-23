/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useFeature } from '../../core/features.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import { BILL_STATUS_LABELS, OPEN_BILL_STATUSES, centsToAmount, postPayment, remainingCents } from '../../core/billPayments.js';
import { changedFields } from '../../core/formFields.js';
import ImportErrors from '../../core/ImportErrors.jsx';
import { useToast } from '../../core/toast.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import BillingManagePage from '../../core/BillingManagePage.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import UtilityAccountsTab from './UtilityAccountsTab.jsx';
import UtilityDelinquencyTab from './UtilityDelinquencyTab.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import RowActions from '../../core/RowActions.jsx';

const UTILITY_TABS = ['accounts', 'batch', 'delinquency', 'rates', 'ledger'];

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
  late_fee_mode: 'percent',
  late_fee_flat: 15,
  late_fee_grace_days: 5,
  tax_cert_min_balance: 50,
  tax_cert_cutoff_month: 11,
  tax_cert_admin_fee: 25,
  tax_cert_county_name: '',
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

const NUMERIC_SETTINGS = Object.keys(EMPTY_SETTINGS).filter((k) => typeof EMPTY_SETTINGS[k] === 'number');
const BILLS_LIMIT = 200;

/** Settings in the form the API takes: number inputs hold text while being edited. */
function settingsPayload(settings) {
  const payload = Object.fromEntries(Object.keys(EMPTY_SETTINGS).map((k) => [k, settings[k]]));
  for (const key of NUMERIC_SETTINGS) {
    payload[key] = Number(settings[key] || (key.endsWith('_divisor') ? EMPTY_SETTINGS[key] : 0));
  }
  payload.fixed_charges = (settings.fixed_charges || [])
    .filter((fc) => String(fc.label || '').trim())
    .map((fc) => ({ label: String(fc.label).trim(), amount: Number(fc.amount || 0) }));
  return payload;
}

export default function UtilityBillingWorkspace({ initialTab = '' }) {
  const showToast = useToast();
  const [section] = useUrlTab('utilities-manage', UTILITY_TABS, 'batch', initialTab);
  const [settings, setSettings] = useState(EMPTY_SETTINGS);
  const [savedSettings, setSavedSettings] = useState(null); // null until the city's settings have loaded
  const [settingsError, setSettingsError] = useState('');
  const [savingSettings, setSavingSettings] = useState(false);

  const csvInputRef = useRef(null);
  const csvImportOn = useFeature('utilities', 'csv_import');
  const [uploadingCsv, setUploadingCsv] = useState(false);
  const [batchResult, setBatchResult] = useState(null);
  const [batches, setBatches] = useState([]);
  const [bills, setBills] = useState([]);
  const [listsLoaded, setListsLoaded] = useState(false);
  const [listsError, setListsError] = useState('');
  const [stripeEnabled, setStripeEnabled] = useState(false);

  const [paymentBill, setPaymentBill] = useState(null);
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState('check');
  const [payRef, setPayRef] = useState('');
  const [recordingPayment, setRecordingPayment] = useState(false);

  const loadSettings = useCallback(async () => {
    try {
      const data = await api('/api/utilities/settings');
      const loaded = { ...EMPTY_SETTINGS, ...data };
      setSettings(loaded);
      setSavedSettings(loaded);
      setSettingsError('');
    } catch (err) {
      setSettingsError(err.message || 'Failed to load utility settings');
    }
  }, []);

  const loadBatchesAndBills = useCallback(async () => {
    try {
      const [batchList, billList, payCfg] = await Promise.all([
        api('/api/utilities/batches'),
        api(`/api/payments/bills?bill_type=utility&limit=${BILLS_LIMIT}`),
        api('/api/payments/config').catch(() => ({ enabled: false })),
      ]);
      setBatches(Array.isArray(batchList) ? batchList : []);
      setBills(Array.isArray(billList) ? billList : []);
      setStripeEnabled(Boolean(payCfg?.enabled));
      setListsLoaded(true);
      setListsError('');
    } catch (err) {
      setListsError(err.message || 'Failed to load utility batches and bills');
    }
  }, []);

  useEffect(() => {
    loadSettings();
    loadBatchesAndBills();
  }, [loadSettings, loadBatchesAndBills]);

  const [settingsSaveError, setSettingsSaveError] = useState(null);
  const handleSaveSettings = async (e) => {
    e.preventDefault();
    setSettingsSaveError(null);
    setSavingSettings(true);
    try {
      const saved = await api('/api/utilities/settings', {
        method: 'PUT',
        body: JSON.stringify(changedFields(settingsPayload(settings), settingsPayload(savedSettings))),
      });
      const loaded = { ...EMPTY_SETTINGS, ...saved };
      setSettings(loaded);
      setSavedSettings(loaded);
      showToast('Saved utility rates & statement settings', 'ok');
    } catch (err) {
      setSettingsSaveError(err);
    } finally {
      setSavingSettings(false);
    }
  };

  const [uploadError, setUploadError] = useState(null);
  const handleCsvUpload = async (e) => {
    e.preventDefault();
    setUploadError(null);
    const file = csvInputRef.current?.files?.[0];
    if (!file) {
      showToast('Please select a CSV file to upload', 'error');
      return;
    }
    setUploadingCsv(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const data = await api('/api/utilities/import-csv', {
        method: 'POST',
        body: fd,
      });
      setBatchResult(data);
      const failed = data.errors?.length || 0;
      showToast(
        `Generated ${data.created_count} utility statements (${data.batch_id})${failed ? `; ${failed} row(s) not billed` : ''}`,
        failed ? 'error' : 'ok',
      );
      if (csvInputRef.current) csvInputRef.current.value = '';
      await loadBatchesAndBills();
    } catch (err) {
      setUploadError(err);
    } finally {
      setUploadingCsv(false);
    }
  };

  const [mailingBatchId, setMailingBatchId] = useState('');
  const [mailProgress, setMailProgress] = useState('');

  const handleMailBatch = async (batchId) => {
    setMailingBatchId(batchId);
    try {
      const prev = await api(`/api/utilities/batches/${encodeURIComponent(batchId)}/mail-preview`);
      if (!prev.configured) {
        showToast('Print & Mail is not configured. Configure it under Admin -> Integrations -> Print & Mail.', 'error');
        return;
      }
      if (!prev.mailable_count) {
        showToast(`No mailable statements in batch ${batchId} (${prev.skipped_already_mailed} already mailed, ${prev.skipped_paperless} paperless, ${prev.skipped_missing_address} missing address).`, 'error');
        return;
      }
      const ok = await confirmAction(
        `Send ${prev.mailable_count} utility statement(s) from batch ${batchId} via ${prev.vendor}?\n`
        + `(Skipped: ${prev.skipped_already_mailed} already mailed, ${prev.skipped_paperless} paperless, ${prev.skipped_missing_address} missing address)`,
      );
      if (!ok) return;
      // The server mails a limited number per request and reports how many are left.
      let sent = 0;
      let failed = 0;
      let remaining = prev.mailable_count;
      try {
        while (remaining > 0) {
          setMailProgress(`Mailing batch ${batchId}: ${sent} of ${prev.mailable_count} sent…`);
          const res = await api(`/api/utilities/batches/${encodeURIComponent(batchId)}/mail`, { method: 'POST' });
          sent += res.sent_count || 0;
          failed += res.failed_count || 0;
          remaining = res.remaining_count || 0;
          if (res.failed_count || !res.sent_count) break;
        }
      } catch (err) {
        throw new Error(`${err.message || 'Mail dispatch failed'}${sent ? ` (${sent} statement(s) were mailed first)` : ''}`);
      } finally {
        setMailProgress('');
        await loadBatchesAndBills();
      }
      showToast(
        `Mailed ${sent} statement(s) via ${prev.vendor}${failed ? ` (${failed} failed)` : ''}${remaining ? `; ${remaining} not sent yet. Send again to continue.` : ''}`,
        failed || remaining ? 'error' : 'ok',
      );
    } catch (err) {
      showToast(err.message || 'Mail dispatch failed', 'error');
    } finally {
      setMailingBatchId('');
    }
  };

  const [recordError, setRecordError] = useState(null);
  const handleRecordPayment = async (e) => {
    e.preventDefault();
    setRecordError(null);
    if (!paymentBill) return;
    setRecordingPayment(true);
    try {
      const recorded = await postPayment(`/api/payments/bills/${paymentBill.id}/record-payment`, {
        payment_amount: payAmount.trim(),
        payment_method: payMethod,
        payment_ref: payRef,
      });
      if (!recorded) return;
      showToast(`Recorded payment on ${paymentBill.reference_number}`, 'ok');
      setPaymentBill(null);
      setPayAmount('');
      setPayRef('');
      await loadBatchesAndBills();
    } catch (err) {
      setRecordError(err);
    } finally {
      setRecordingPayment(false);
    }
  };

  const handlePayOnline = async (bill) => {
    try {
      const res = await api('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: 'bill', item_id: bill.id }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) {
        window.location.assign(safeUrl);
      }
    } catch (err) {
      showToast(err.message || 'Failed to start online payment', 'error');
    }
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1rem' }}>
      {settingsError && (section === 'rates' || section === 'delinquency') && (
        <div className="error-msg" role="alert">
          {settingsError} <button type="button" className="btn sm" onClick={loadSettings}>Try again</button>
        </div>
      )}
      {section === 'accounts' && <UtilityAccountsTab />}

      {section === 'delinquency' && <UtilityDelinquencyTab settings={savedSettings} />}

      {section === 'ledger' && (
        <BillingManagePage
          fixedBillType="utility"
          pageTitle="Statements & Ledger"
          pageSubtitle="Manage water, sewer, and trash utility statements, late fees, and GL reconciliation."
          sectionKey="utilities-manage"
          hideTabs
        />
      )}

      {section === 'rates' && (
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

          <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
            <h2 style={{ margin: 0 }}>Water & Sewer Rates</h2>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.75rem' }}>
              <label className="field"><span>Water Rate ($ per divisor)</span><input name="water_rate_per_unit" type="number" step="0.0001" value={settings.water_rate_per_unit} onChange={(e) => setSettings({ ...settings, water_rate_per_unit: e.target.value })} /></label>
              <label className="field"><span>Water Unit Divisor</span><input name="water_unit_divisor" type="number" step="1" value={settings.water_unit_divisor} onChange={(e) => setSettings({ ...settings, water_unit_divisor: e.target.value })} /></label>
              <label className="field"><span>Water Minimum Charge ($)</span><input name="water_min_charge" type="number" step="0.01" value={settings.water_min_charge} onChange={(e) => setSettings({ ...settings, water_min_charge: e.target.value })} /></label>
              <label className="field"><span>Sewer Rate ($ per divisor)</span><input name="sewer_rate_per_unit" type="number" step="0.0001" value={settings.sewer_rate_per_unit} onChange={(e) => setSettings({ ...settings, sewer_rate_per_unit: e.target.value })} /></label>
              <label className="field"><span>Sewer Unit Divisor</span><input name="sewer_unit_divisor" type="number" step="1" value={settings.sewer_unit_divisor} onChange={(e) => setSettings({ ...settings, sewer_unit_divisor: e.target.value })} /></label>
              <label className="field"><span>Sewer Min Charge ($)</span><input name="sewer_min_charge" type="number" step="0.01" value={settings.sewer_min_charge} onChange={(e) => setSettings({ ...settings, sewer_min_charge: e.target.value })} /></label>
              <label className="field"><span>Default GL Account</span><input name="gl_account_code" value={settings.gl_account_code} onChange={(e) => setSettings({ ...settings, gl_account_code: e.target.value })} /></label>
            </div>

            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '.4rem' }}>
                <strong>Fixed Charges & Surcharges</strong>
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => setSettings({ ...settings, fixed_charges: [...(settings.fixed_charges || []), { label: '', amount: 0 }] })}
                >
                  + Add Charge
                </button>
              </div>
              {(settings.fixed_charges || []).map((fc, idx) => (
                <div key={idx} style={{ display: 'flex', gap: '.5rem', marginBottom: '.4rem' }}>
                  <label className="labelled-field" style={{ flex: '2 1 min(220px, 100%)' }}>
                    <span>Charge Description</span>
                    <input aria-label="Charge Description (e.g. STATE SURCHARGE)"
                      placeholder="Charge Description (e.g. STATE SURCHARGE)"
                      value={fc.label}
                      onChange={(e) => {
                        const next = [...settings.fixed_charges];
                        next[idx] = { ...next[idx], label: e.target.value };
                        setSettings({ ...settings, fixed_charges: next });
                      }}
                    />
                  </label>
                  <label className="labelled-field">
                    <span>Amount</span>
                    <input aria-label="Amount"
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
                  </label>
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`Remove fixed charge ${fc.label || idx + 1}`}
                    onClick={() => setSettings({ ...settings, fixed_charges: settings.fixed_charges.filter((_, i) => i !== idx) })}
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
            <h2 style={{ margin: 0 }}>Late Fee &amp; Property Tax Certification Rules (City-Specific)</h2>
            <p className="muted" style={{ margin: 0, fontSize: '.9rem' }}>
              Configure how delinquent utility balances accrue late penalties and qualify for annual county property tax certification.
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.75rem' }}>
              <label>
                Late Fee Calculation Mode
                <select
                  value={settings.late_fee_mode || 'percent'}
                  onChange={(e) => setSettings({ ...settings, late_fee_mode: e.target.value })}
                >
                  <option value="percent">Percentage of unpaid balance</option>
                  <option value="flat">Flat dollar fee</option>
                  <option value="both">Flat fee + percentage</option>
                </select>
              </label>
              <label>
                Late Penalty (%)
                <input
                  type="number"
                  step="0.01"
                  value={settings.late_penalty_pct ?? 5}
                  onChange={(e) => setSettings({ ...settings, late_penalty_pct: e.target.value })}
                />
              </label>
              <label>
                Flat Late Fee ($)
                <input
                  type="number"
                  step="0.01"
                  value={settings.late_fee_flat ?? 15}
                  onChange={(e) => setSettings({ ...settings, late_fee_flat: e.target.value })}
                />
              </label>
              <label>
                Grace Period (Days)
                <input
                  type="number"
                  value={settings.late_fee_grace_days ?? 5}
                  onChange={(e) => setSettings({ ...settings, late_fee_grace_days: e.target.value })}
                />
              </label>
              <label>
                Tax Cert Minimum Balance ($)
                <input
                  type="number"
                  step="0.01"
                  value={settings.tax_cert_min_balance ?? 50}
                  onChange={(e) => setSettings({ ...settings, tax_cert_min_balance: e.target.value })}
                />
              </label>
              <label>
                Tax Cert Admin Fee ($)
                <input
                  type="number"
                  step="0.01"
                  value={settings.tax_cert_admin_fee ?? 25}
                  onChange={(e) => setSettings({ ...settings, tax_cert_admin_fee: e.target.value })}
                />
              </label>
              <label>
                Certification Cutoff Month (1–12)
                <input
                  type="number"
                  min="1"
                  max="12"
                  value={settings.tax_cert_cutoff_month ?? 11}
                  onChange={(e) => setSettings({ ...settings, tax_cert_cutoff_month: e.target.value })}
                />
              </label>
              <label>
                County Auditor / Treasurer Name
                <input
                  value={settings.tax_cert_county_name || ''}
                  onChange={(e) => setSettings({ ...settings, tax_cert_county_name: e.target.value })}
                  placeholder="e.g. Example County Auditor"
                />
              </label>
            </div>
          </div>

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
      )}

      {section === 'batch' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1.25rem' }}>
          <h1 style={{ margin: 0 }}>Meter Reader &amp; Billing</h1>
          {csvImportOn && (
            <form onSubmit={handleCsvUpload} className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
              <FormError error={uploadError} />
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
                <div>
                  <h2 style={{ margin: 0 }}>Upload CSV to Generate Utility Bills</h2>
                  <p style={{ margin: '.25rem 0 0', fontSize: '.85rem', color: 'var(--cd-slate-600)' }}>
                    Upload a CSV of customer meter readings. Charges are calculated from your saved Water & Sewer Rates, saved as payable bills, and compiled into a combined multi-page PDF.
                  </p>
                </div>
                <a className="btn sm" href="/api/utilities/csv-template" download>
                  Download CSV Template
                </a>
              </div>
              <div style={{ display: 'flex', gap: '.75rem', alignItems: 'center', flexWrap: 'wrap' }}>
                <input aria-label="Upload meter readings CSV file" ref={csvInputRef} type="file" accept=".csv,text/csv" />
                <BusyButton type="submit" className="btn primary" busy={uploadingCsv}>
                  {uploadingCsv ? 'Generating Statements…' : 'Upload CSV & Generate Bills PDF'}
                </BusyButton>
              </div>
              {batchResult && (
                <div style={{ background: 'var(--cd-green-50)', border: '1px solid var(--cd-green-200)', borderRadius: '8px', padding: '.75rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '.5rem' }}>
                  <div>
                    <strong>Batch {batchResult.batch_id}:</strong> {batchResult.created_count} utility bills generated.
                  </div>
                  <div className="actions" style={{ gap: '.4rem' }}>
                    <a className="btn sm primary" href={safeHttpUrl(batchResult.pdf_url) || '#'} target="_blank" rel="noreferrer">
                      Download Combined Statements PDF ({batchResult.created_count} pages)
                    <span className="sr-only"> (opens in new tab)</span></a>
                    <BusyButton
                      type="button"
                      className="btn sm"
                      busy={mailingBatchId === batchResult.batch_id}
                      onClick={() => handleMailBatch(batchResult.batch_id)}
                    >
                      {mailingBatchId === batchResult.batch_id ? 'Mailing…' : 'Send via Mail Service'}
                    </BusyButton>
                  </div>
                </div>
              )}
              <ImportErrors errors={batchResult?.errors} />
            </form>
          )}

          {mailProgress && <p role="status" style={{ margin: 0 }}>{mailProgress}</p>}
          {listsError && (
            <div className="error-msg" role="alert">
              {listsError} <button type="button" className="btn sm" onClick={loadBatchesAndBills}>Try again</button>
            </div>
          )}

          {batches.length > 0 && (
            <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.5rem' }}>
              <h2 style={{ margin: 0 }}>Recent Statement Batches</h2>
              <div role="region" aria-label="Recent Statement Batches" tabIndex={0} style={{ overflowX: 'auto' }}>
                <DataTable aria-label="Recent Statement Batches" className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Batch ID</th>
                      <th scope="col">Billing Date</th>
                      <th scope="col">Bills</th>
                      <th scope="col">Paid</th>
                      <th scope="col"><span className="sr-only">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {batches.map((b) => (
                      <tr key={b.batch_id}>
                        <td><strong>{b.batch_id}</strong></td>
                        <td>{formatDateOnly(b.billing_date, '—')}</td>
                        <td>{b.bill_count}</td>
                        <td>{b.paid_count} / {b.bill_count}</td>
                        <td>
                          <RowActions label={`More actions for batch ${b.batch_id}`}>
                          <BusyButton
                            type="button"
                            className="btn sm primary"
                            aria-label={`Send via Mail Service for batch ${b.batch_id}`}
                            busy={mailingBatchId === b.batch_id}
                            onClick={() => handleMailBatch(b.batch_id)}
                          >
                            {mailingBatchId === b.batch_id ? 'Mailing…' : 'Send via Mail Service'}
                          </BusyButton>
                          <a className="btn sm" aria-label={`Download All Statements PDF for batch ${b.batch_id} (opens in new tab)`} href={safeHttpUrl(b.pdf_url) || '#'} target="_blank" rel="noreferrer">
                            Download All Statements PDF
                          <span className="sr-only"> (opens in new tab)</span></a>
                        </RowActions>
                      </td>
                      </tr>
                    ))}
                  </tbody>
                </DataTable>
              </div>
            </div>
          )}

          <div className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem' }}>
            <h2 style={{ margin: 0 }}>Utility Bills ({bills.length}{bills.length === BILLS_LIMIT ? '+' : ''})</h2>
            {bills.length === BILLS_LIMIT && (
              <p style={{ margin: 0 }}>Showing the newest {BILLS_LIMIT} bills. Older ones are in the Statements &amp; Ledger view.</p>
            )}
            {!listsLoaded ? (
              !listsError && <LoadingSkeleton variant="table" label="Loading bills…" />
            ) : bills.length === 0 ? (
              <p style={{ margin: 0, color: 'var(--cd-slate-600)' }}>No utility bills generated yet.{csvImportOn ? ' Upload a CSV above to get started.' : ''}</p>
            ) : (
              <div role="region" aria-label="Utility Bills" tabIndex={0} style={{ overflowX: 'auto' }}>
                <DataTable aria-label="Utility Bills" className="data-table">
                  <thead>
                    <tr>
                      <th scope="col">Ref #</th>
                      <th scope="col">Account #</th>
                      <th scope="col">Customer</th>
                      <th scope="col">Service Address</th>
                      <th scope="col">Due Date</th>
                      <th scope="col">Amount Due</th>
                      <th scope="col">Status</th>
                      <th scope="col">Mail Status</th>
                      <th scope="col">Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {bills.map((b) => (
                      <tr key={b.id}>
                        <td>{b.reference_number}</td>
                        <td><strong>{b.account_number}</strong></td>
                        <td>{b.payer_name || '—'}</td>
                        <td>{b.service_address || '—'}</td>
                        <td>{formatDateOnly(b.due_date, '—')}</td>
                        <td>
                          <strong>{b.amount_due}</strong>
                          {b.amount_paid && <div className="muted" style={{ fontSize: '.78rem' }}>Paid: {b.amount_paid}</div>}
                        </td>
                        <td>{BILL_STATUS_LABELS[b.payment_status] || b.payment_status}</td>
                        <td>
                          {b.mail_status ? (
                            <span className={`badge ${b.mail_status === 'delivered' ? 'ok' : (b.mail_status === 'failed' || b.mail_status === 'returned' ? 'danger' : 'review')}`}>
                              {b.mail_status}
                            </span>
                          ) : '—'}
                        </td>
                        <td>
                          <RowActions label={`More actions for bill ${b.reference_number}`}>
                          {OPEN_BILL_STATUSES.includes(b.payment_status) && (
                            <>
                              <button
                                type="button"
                                className="btn sm primary"
                                aria-label={`Record Payment for bill ${b.reference_number}`}
                                onClick={() => {
                                  setPaymentBill(b);
                                  setPayAmount(centsToAmount(remainingCents(b)));
                                }}
                              >
                                Record Payment
                              </button>
                              {stripeEnabled && (
                                <button
                                  type="button"
                                  className="btn sm"
                                  aria-label={`Pay Online for bill ${b.reference_number}`}
                                  onClick={() => handlePayOnline(b)}
                                >
                                  Pay Online
                                </button>
                              )}
                            </>
                          )}
                          <a
                            className="btn sm"
                            aria-label={`PDF receipt for bill ${b.reference_number} (opens in new tab)`}
                            href={`/api/payments/bills/${b.id}/receipt.pdf`}
                            target="_blank"
                            rel="noreferrer"
                          >
                            PDF
                          <span className="sr-only"> (opens in new tab)</span></a>
                        </RowActions>
                      </td>
                      </tr>
                    ))}
                  </tbody>
                </DataTable>
              </div>
            )}
          </div>

          {paymentBill && (
            <form onSubmit={handleRecordPayment} className="card" style={{ padding: '1rem', display: 'grid', gap: '.75rem', border: '2px solid var(--cd-primary)' }}>
              <FormError error={recordError} />
              <h2 style={{ margin: 0 }}>Record Payment — {paymentBill.reference_number} ({paymentBill.account_number})</h2>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.65rem' }}>
                <label className="field"><span>Amount ($)<RequiredMark /></span><input name="payment_amount" required value={payAmount} onChange={(e) => setPayAmount(e.target.value)} /></label>
                <label className="field">
                  <span>Method</span>
                  <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
                    <option value="check">Check</option>
                    <option value="ach">ACH / Direct Withdrawal</option>
                    <option value="cash">Cash</option>
                    <option value="card">Card (Counter)</option>
                  </select>
                </label>
                <label className="field"><span>Check / Reference #</span><input name="payment_ref" value={payRef} onChange={(e) => setPayRef(e.target.value)} /></label>
              </div>
              <div style={{ display: 'flex', gap: '.5rem' }}>
                <BusyButton type="submit" className="btn primary" busy={recordingPayment}>
                  {recordingPayment ? 'Saving…' : 'Confirm Payment'}
                </BusyButton>
                <button type="button" className="btn" onClick={() => setPaymentBill(null)}>
                  Cancel
                </button>
              </div>
            </form>
          )}
        </div>
      )}
    </div>
  );
}
