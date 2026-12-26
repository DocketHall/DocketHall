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
import { confirmPayment, postPayment, remainingCents } from '../../../core/billPayments.js';
import { formatCents } from '../../../core/money.js';
import { validationError } from '../../../core/http.js';
import { changedFields } from '../../../core/formFields.js';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import { EMPTY_SETTINGS, outsideRateErrors, settingsPayload } from './constants.js';
import type { FormEvent } from 'react';
import type { useUtilityData } from './useUtilityData.js';
import type { CsvBatchResult, StatementBatch, Thrown, UtilityBill, UtilitySettings } from '../types.js';

interface MailPreview {
  configured?: boolean;
  mailable_count: number;
  skipped_already_mailed: number;
  skipped_paperless: number;
  skipped_missing_address: number;
  vendor?: string;
}

export type UtilityViewModel = ReturnType<typeof useUtilityData> & ReturnType<typeof useUtilityActions>;

export function useUtilityActions(data: ReturnType<typeof useUtilityData>) {
  const { setSavingSettings, settings, savedSettings, setSettings, setSavedSettings, showToast, csvInputRef, setUploadingCsv, setBatchResult, loadBatchesAndBills, paymentBill, setRecordingPayment, payAmount, payMethod, payRef, setPaymentBill, setPayAmount, setPayRef } = data;
  const [settingsSaveError, setSettingsSaveError] = useState<unknown>(null);
  const handleSaveSettings = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSettingsSaveError(null);
    setSavingSettings(true);
    try {
      const saved = await api<Partial<UtilitySettings>>('/api/utilities/settings', {
        method: 'PUT',
        body: JSON.stringify(changedFields(settingsPayload(settings), settingsPayload(savedSettings!))),
      });
      const loaded = { ...EMPTY_SETTINGS, ...saved };
      setSettings(loaded);
      setSavedSettings(loaded);
      showToast('Saved utility rates & statement settings', 'ok');
    } catch (err) {
      const { detail } = (err || {}) as { detail?: unknown };
      setSettingsSaveError(Array.isArray(detail) ? validationError(outsideRateErrors(detail)) : err);
    } finally {
      setSavingSettings(false);
    }
  };

  const [uploadError, setUploadError] = useState<unknown>(null);
  const handleCsvUpload = async (e: FormEvent<HTMLFormElement>) => {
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
      const data = await api<CsvBatchResult>('/api/utilities/import-csv', {
        method: 'POST',
        body: fd,
      });
      setBatchResult(data);
      const failed = data.errors?.length || 0;
      const created = data.new_accounts?.length || 0;
      showToast(
        `Generated ${data.created_count} utility statements (${data.batch_id})${failed ? `; ${failed} row(s) not billed` : ''}${created ? `; ${created} new account(s) created` : ''}`,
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

  const handleMailBatch = async (batchId: string) => {
    setMailingBatchId(batchId);
    try {
      const prev = await api<MailPreview>(`/api/utilities/batches/${encodeURIComponent(batchId)}/mail-preview`);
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
          const res = await api<{ sent_count?: number; failed_count?: number; remaining_count?: number }>(`/api/utilities/batches/${encodeURIComponent(batchId)}/mail`, { method: 'POST' });
          sent += res.sent_count || 0;
          failed += res.failed_count || 0;
          remaining = res.remaining_count || 0;
          if (res.failed_count || !res.sent_count) break;
        }
      } catch (err) {
        throw new Error(`${(err as Thrown).message || 'Mail dispatch failed'}${sent ? ` (${sent} statement(s) were mailed first)` : ''}`);
      } finally {
        setMailProgress('');
        await loadBatchesAndBills();
      }
      showToast(
        `Mailed ${sent} statement(s) via ${prev.vendor}${failed ? ` (${failed} failed)` : ''}${remaining ? `; ${remaining} not sent yet. Send again to continue.` : ''}`,
        failed || remaining ? 'error' : 'ok',
      );
    } catch (err) {
      showToast((err as Thrown).message || 'Mail dispatch failed', 'error');
    } finally {
      setMailingBatchId('');
    }
  };

  const [emailingBatchId, setEmailingBatchId] = useState('');
  const sendEmails = async (url: string, question: string) => {
    if (!(await confirmAction(question))) return;
    try {
      const { emailed } = await api<{ emailed: number }>(url, { method: 'POST' });
      showToast(`Emailed ${emailed} statement(s)`, 'ok');
    } catch (err) {
      showToast((err as Thrown).message || 'The statements were not emailed', 'error');
    }
    await loadBatchesAndBills();
  };
  const handleEmailBatch = async (batch: StatementBatch) => {
    setEmailingBatchId(batch.batch_id);
    await sendEmails(
      `/api/utilities/batches/${encodeURIComponent(batch.batch_id)}/email`,
      `Email ${batch.held_count} resident(s) that their statement in batch ${batch.batch_id} is ready? An email cannot be taken back.`,
    );
    setEmailingBatchId('');
  };
  const handleEmailBill = (bill: UtilityBill) => sendEmails(
    `/api/utilities/bills/${bill.id}/email`,
    `Email ${bill.payer_email} that bill ${bill.reference_number} for ${bill.amount_due} is ready? An email cannot be taken back.`,
  );

  const [recordError, setRecordError] = useState<unknown>(null);
  const handleRecordPayment = async (e: FormEvent<HTMLFormElement>) => {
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

  const handlePayOnline = async (bill: UtilityBill) => {
    if (!(await confirmPayment(`bill ${bill.reference_number}`, `${formatCents(remainingCents(bill))}`))) return;
    try {
      const res = await api<{ checkout_url?: string }>('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: 'bill', item_id: bill.id }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) {
        window.location.assign(safeUrl);
      }
    } catch (err) {
      showToast((err as Thrown).message || 'Failed to start online payment', 'error');
    }
  };

  return { handleSaveSettings, handleCsvUpload, handleMailBatch, emailingBatchId, handleEmailBatch, handleEmailBill, handleRecordPayment, handlePayOnline, settingsSaveError, setSettingsSaveError, uploadError, setUploadError, mailingBatchId, setMailingBatchId, mailProgress, setMailProgress, recordError, setRecordError };
}
