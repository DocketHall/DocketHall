/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useState } from 'react';
import { withTold } from '../../../core/mailStatus.js';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { validationError } from '../../../core/http.js';
import { changedFields } from '../../../core/formFields.js';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import { outsideRateErrors, settingsPayload } from './constants.js';
import type { FormEvent } from 'react';
import type { useUtilityData } from './useUtilityData.js';
import type { StatementBatch, Thrown, UtilityBill } from '../types.js';
import { counted } from '../../../core/words.js';
import type {
  BillOut,
  CheckoutOut,
  CsvBatchResultOut,
  MailedBillsOut,
  UtilitySettingsOut,
} from '../../../core/apiTypes/index.js';

export type UtilityViewModel = ReturnType<typeof useUtilityData> & ReturnType<typeof useUtilityActions>;

/** Statements are bills too, and the ledger shows them. */
const refreshStatements = () => refresh('/api/utilities', '/api/payments/bills');

export function useUtilityActions(data: ReturnType<typeof useUtilityData>) {
  const { setSavingSettings, settings, savedSettings, keepSaved, showToast, csvInputRef, setUploadingCsv, setBatchResult, paymentBill, setRecordingPayment, payAmount, payMethod, payRef, setPaymentBill, setPayAmount, setPayRef } = data;
  const [settingsSaveError, setSettingsSaveError] = useState<unknown>(null);
  const handleSaveSettings = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSettingsSaveError(null);
    setSavingSettings(true);
    try {
      const opened = savedSettings!;
      const saved = await api<UtilitySettingsOut>('/api/utilities/settings', {
        method: 'PUT',
        body: JSON.stringify(changedFields(settingsPayload(settings), settingsPayload(opened))),
        opened,
      });
      keepSaved(saved);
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
      const data = await api<CsvBatchResultOut>('/api/utilities/import-csv', {
        method: 'POST',
        body: fd,
      });
      setBatchResult(data);
      const failed = data.errors?.length || 0;
      const created = data.new_accounts?.length || 0;
      showToast(
        `Generated ${counted(data.created_count, 'utility statement')} (${data.batch_id})${failed ? `; ${counted(failed, 'row')} not billed` : ''}${created ? `; ${counted(created, 'new account')} created` : ''}`,
        failed ? 'error' : 'ok',
      );
      if (csvInputRef.current) csvInputRef.current.value = '';
      await refreshStatements();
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
      // The server asks once, mails a limited number per request and reports how many are left. Sending that number back goes on without a new question.
      let sent = 0;
      let failed = 0;
      let remaining = 0;
      try {
        do {
          setMailProgress(sent ? `Mailing batch ${batchId}: ${sent} sent, ${remaining} to go…` : `Mailing batch ${batchId}…`);
          const res = await api<MailedBillsOut>(`/api/utilities/batches/${encodeURIComponent(batchId)}/mail${remaining ? `?remaining=${remaining}` : ''}`, { method: 'POST' });
          sent += res.sent_count || 0;
          failed += res.failed_count || 0;
          remaining = res.remaining_count || 0;
          if (res.failed_count || !res.sent_count) break;
        } while (remaining > 0);
      } catch (err) {
        throw new Error(`${(err as Thrown).message || 'Mail dispatch failed'}${sent ? ` (${counted(sent, 'statement was', 'statements were')} mailed first)` : ''}`);
      } finally {
        setMailProgress('');
        await refreshStatements();
      }
      showToast(
        `Mailed ${counted(sent, 'statement')}${failed ? ` (${failed} failed)` : ''}${remaining ? `; ${remaining} not sent yet. Send again to continue.` : ''}`,
        failed || remaining ? 'error' : 'ok',
      );
    } catch (err) {
      showToast((err as Thrown).message || 'Mail dispatch failed', 'error');
    } finally {
      setMailingBatchId('');
    }
  };

  const [emailingBatchId, setEmailingBatchId] = useState('');
  const sendEmails = async (url: string) => {
    try {
      const { emailed } = await api<{ emailed: number }>(url, { method: 'POST' });
      showToast(`Emailed ${counted(emailed, 'statement')}`, 'ok');
    } catch (err) {
      showToast((err as Thrown).message || 'The statements were not emailed', 'error');
    }
    await refreshStatements();
  };
  const handleEmailBatch = async (batch: StatementBatch) => {
    setEmailingBatchId(batch.batch_id);
    await sendEmails(`/api/utilities/batches/${encodeURIComponent(batch.batch_id)}/email`);
    setEmailingBatchId('');
  };
  const handleEmailBill = (bill: UtilityBill) => sendEmails(`/api/utilities/bills/${bill.id}/email`);

  const [recordError, setRecordError] = useState<unknown>(null);
  const handleRecordPayment = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setRecordError(null);
    if (!paymentBill) return;
    setRecordingPayment(true);
    try {
      const saved = await api<BillOut>(`/api/payments/bills/${paymentBill.id}/record-payment`, {
        method: 'POST',
        body: { payment_amount: payAmount.trim(), payment_method: payMethod, payment_ref: payRef },
      });
      showToast(withTold(`Recorded payment on ${paymentBill.reference_number}`, saved), 'ok');
      setPaymentBill(null);
      setPayAmount('');
      setPayRef('');
      await refreshStatements();
    } catch (err) {
      setRecordError(err);
    } finally {
      setRecordingPayment(false);
    }
  };

  const handlePayOnline = async (bill: UtilityBill) => {
    try {
      const res = await api<CheckoutOut>('/api/payments/checkout', {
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
