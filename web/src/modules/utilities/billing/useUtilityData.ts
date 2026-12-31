/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useMemo, useRef, useState } from 'react';
import { useFeature } from '../../../core/features.js';
import { listOf, together } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { useToast } from '../../../core/toast.jsx';
import { EMPTY_SETTINGS, BILLS_LIMIT } from './constants.js';
import type { CsvBatchResult, UtilityBill, UtilitySettings } from '../types.js';
import type { BillOut, PaymentConfigOut, StatementBatchOut, UtilitySettingsOut } from '../../../core/apiTypes/index.js';

const SAID = { fallback: 'Failed to load utility batches and bills' };

/** The rates form: the city's settings, null until they have loaded, and what is typed over them. */
function useSettingsForm() {
  const { data, error, reload, change } = useApi<UtilitySettingsOut>('/api/utilities/settings', { once: true, fallback: 'Failed to load utility settings' });
  const savedSettings = useMemo<UtilitySettings | null>(() => (data ? { ...EMPTY_SETTINGS, ...data } : null), [data]);
  const [typed, setTyped] = useState<UtilitySettings | null>(null);
  return {
    savedSettings, settings: typed ?? savedSettings ?? EMPTY_SETTINGS, settingsError: error, retrySettings: reload,
    // Nothing can be typed over rates that are not known yet.
    setSettings: (next: UtilitySettings) => { if (savedSettings) setTyped(next); },
    keepSaved: (saved: UtilitySettingsOut) => {
      change(() => saved);
      setTyped({ ...EMPTY_SETTINGS, ...saved });
    },
  };
}

export function useUtilityData() {
  const showToast = useToast();
  const settingsForm = useSettingsForm();
  const [savingSettings, setSavingSettings] = useState(false);

  const csvInputRef = useRef<HTMLInputElement | null>(null);
  const csvImportOn = useFeature('utilities', 'csv_import');
  const [uploadingCsv, setUploadingCsv] = useState(false);
  const [batchResult, setBatchResult] = useState<CsvBatchResult | null>(null);
  const batches = useApi<StatementBatchOut[]>('/api/utilities/batches', SAID);
  const bills = useApi<BillOut[]>(`/api/payments/bills?bill_type=utility&limit=${BILLS_LIMIT}`, SAID);
  const config = useApi<PaymentConfigOut>('/api/payments/config', SAID);
  const lists = together(batches, bills, config);

  const [paymentBill, setPaymentBill] = useState<UtilityBill | null>(null);
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState('check');
  const [payRef, setPayRef] = useState('');
  const [recordingPayment, setRecordingPayment] = useState(false);

  return {
    showToast, ...settingsForm, savingSettings, setSavingSettings,
    csvInputRef, csvImportOn, uploadingCsv, setUploadingCsv, batchResult, setBatchResult,
    batches: listOf(batches.data), bills: listOf(bills.data), stripeEnabled: Boolean(config.data?.enabled),
    listsLoaded: Boolean(batches.data && bills.data && config.data), listsError: lists.error, retryLists: lists.reload,
    paymentBill, setPaymentBill, payAmount, setPayAmount, payMethod, setPayMethod, payRef, setPayRef, recordingPayment, setRecordingPayment,
  };
}
