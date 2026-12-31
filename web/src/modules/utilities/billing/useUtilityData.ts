/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { useFeature } from '../../../core/features.js';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { EMPTY_SETTINGS, BILLS_LIMIT } from './constants.js';
import type { CsvBatchResult, StatementBatch, Thrown, UtilityBill, UtilitySettings } from '../types.js';
import type { BillOut, PaymentConfigOut, StatementBatchOut, UtilitySettingsOut } from '../../../core/apiTypes/index.js';

export function useUtilityData() {
  const showToast = useToast();
  const [settings, setSettings] = useState<UtilitySettings>(EMPTY_SETTINGS);
  const [savedSettings, setSavedSettings] = useState<UtilitySettings | null>(null); // null until the city's settings have loaded
  const [settingsError, setSettingsError] = useState('');
  const [savingSettings, setSavingSettings] = useState(false);

  const csvInputRef = useRef<HTMLInputElement | null>(null);
  const csvImportOn = useFeature('utilities', 'csv_import');
  const [uploadingCsv, setUploadingCsv] = useState(false);
  const [batchResult, setBatchResult] = useState<CsvBatchResult | null>(null);
  const [batches, setBatches] = useState<StatementBatch[]>([]);
  const [bills, setBills] = useState<UtilityBill[]>([]);
  const [listsLoaded, setListsLoaded] = useState(false);
  const [listsError, setListsError] = useState('');
  const [stripeEnabled, setStripeEnabled] = useState(false);

  const [paymentBill, setPaymentBill] = useState<UtilityBill | null>(null);
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState('check');
  const [payRef, setPayRef] = useState('');
  const [recordingPayment, setRecordingPayment] = useState(false);

  const loadSettings = useCallback(async () => {
    try {
      const data = await api<UtilitySettingsOut>('/api/utilities/settings');
      const loaded = { ...EMPTY_SETTINGS, ...data };
      setSettings(loaded);
      setSavedSettings(loaded);
      setSettingsError('');
    } catch (err) {
      setSettingsError((err as Thrown).message || 'Failed to load utility settings');
    }
  }, []);

  const loadBatchesAndBills = useCallback(async () => {
    try {
      const [batchList, billList, payCfg] = await Promise.all([
        api<StatementBatchOut[]>('/api/utilities/batches'),
        api<BillOut[]>(`/api/payments/bills?bill_type=utility&limit=${BILLS_LIMIT}`),
        api<PaymentConfigOut>('/api/payments/config'),
      ]);
      setBatches(Array.isArray(batchList) ? batchList : []);
      setBills(Array.isArray(billList) ? billList : []);
      setStripeEnabled(Boolean(payCfg?.enabled));
      setListsLoaded(true);
      setListsError('');
    } catch (err) {
      setListsError((err as Thrown).message || 'Failed to load utility batches and bills');
    }
  }, []);

  useEffect(() => {
    void loadSettings();
    void loadBatchesAndBills();
  }, [loadSettings, loadBatchesAndBills]);

  return { showToast, csvInputRef, csvImportOn, loadSettings, loadBatchesAndBills, settings, setSettings, savedSettings, setSavedSettings, settingsError, setSettingsError, savingSettings, setSavingSettings, uploadingCsv, setUploadingCsv, batchResult, setBatchResult, batches, setBatches, bills, setBills, listsLoaded, setListsLoaded, listsError, setListsError, stripeEnabled, setStripeEnabled, paymentBill, setPaymentBill, payAmount, setPayAmount, payMethod, setPayMethod, payRef, setPayRef, recordingPayment, setRecordingPayment };
}
