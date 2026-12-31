/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import { useState } from 'react';
import CsvUploadForm from './CsvUploadForm.jsx';
import StatementBatches from './StatementBatches.jsx';
import UtilityBills from './UtilityBills.jsx';
import RecordPaymentForm from './RecordPaymentForm.jsx';
import { BILLS_LIMIT } from './constants.js';
import { useFeature } from '../../../core/features.js';
import { listOf, together } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import LoadError from '../../../core/LoadError.jsx';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';
import type { BatchSending } from './useBatchSending.js';
import type { CsvBatchResult, UtilityBill } from '../types.js';
import type { BillOut, PaymentConfigOut, StatementBatchOut } from '../../../core/apiTypes/index.js';

const SAID = { fallback: 'Failed to load utility batches and bills' };

export default function BatchBilling({ imported, onImported, sending }: {
  imported: CsvBatchResult | null;
  onImported: (result: CsvBatchResult) => void;
  sending: BatchSending;
}) {
  const csvImportOn = useFeature('utilities', 'csv_import');
  const batches = useApi<StatementBatchOut[]>('/api/utilities/batches', SAID);
  const bills = useApi<BillOut[]>(`/api/payments/bills?bill_type=utility&limit=${BILLS_LIMIT}`, SAID);
  const config = useApi<PaymentConfigOut>('/api/payments/config', SAID);
  const lists = together(batches, bills, config);
  const [paymentBill, setPaymentBill] = useState<UtilityBill | null>(null);
  // Payments that arrive together are often paid the same way.
  const [method, setMethod] = useState('check');
  // The form opens below every bill in the list, so go to it, and back to the bill afterwards.
  const paymentHeadingRef = useViewFocus(paymentBill?.id);
  useSpokenMessage(sending.progress);
  return (
    <div className="single-column">
      <h1 className="flush">Meter Reader &amp; Billing</h1>
      {csvImportOn && <CsvUploadForm imported={imported} onImported={onImported} batches={listOf(batches.data)} sending={sending} />}

      {sending.progress && <p className="flush">{sending.progress}</p>}
      {lists.error && (
        <LoadError message={lists.error} onRetry={lists.reload} />
      )}

      {listOf(batches.data).length > 0 && <StatementBatches batches={listOf(batches.data)} sending={sending} />}
      <UtilityBills
        bills={listOf(bills.data)}
        loaded={Boolean(batches.data && bills.data && config.data)}
        failed={Boolean(lists.error)}
        csvImportOn={csvImportOn}
        stripeEnabled={Boolean(config.data?.enabled)}
        onRecordPayment={setPaymentBill}
      />
      {paymentBill && (
        <RecordPaymentForm
          key={paymentBill.id}
          bill={paymentBill}
          method={method}
          headingRef={paymentHeadingRef}
          onRecorded={(used) => { setMethod(used); setPaymentBill(null); }}
          onCancel={() => setPaymentBill(null)}
        />
      )}
    </div>
  );
}
