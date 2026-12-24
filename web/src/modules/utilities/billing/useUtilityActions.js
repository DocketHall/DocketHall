/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useState } from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import { centsToAmount, confirmPayment, postPayment, remainingCents } from '../../../core/billPayments.js';
import { validationError } from '../../../core/http.js';
import { changedFields } from '../../../core/formFields.js';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import { EMPTY_SETTINGS, outsideRateErrors, settingsPayload } from './constants.js';

export function useUtilityActions(data) {
  const { setSavingSettings, settings, savedSettings, setSettings, setSavedSettings, showToast, csvInputRef, setUploadingCsv, setBatchResult, loadBatchesAndBills, paymentBill, setRecordingPayment, payAmount, payMethod, payRef, setPaymentBill, setPayAmount, setPayRef } = data;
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
      setSettingsSaveError(Array.isArray(err?.detail) ? validationError(outsideRateErrors(err.detail)) : err);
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
      setUploadError(validationError([{ loc: ['body', 'file'], msg: 'Choose a CSV file to upload' }]));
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
    if (!(await confirmPayment(`bill ${bill.reference_number}`, `$${centsToAmount(remainingCents(bill))}`))) return;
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

  return { handleSaveSettings, handleCsvUpload, handleMailBatch, handleRecordPayment, handlePayOnline, settingsSaveError, setSettingsSaveError, uploadError, setUploadError, mailingBatchId, setMailingBatchId, mailProgress, setMailProgress, recordError, setRecordError };
}
