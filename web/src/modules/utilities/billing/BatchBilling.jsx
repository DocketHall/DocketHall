/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import CsvUploadForm from './CsvUploadForm.jsx';
import StatementBatches from './StatementBatches.jsx';
import UtilityBills from './UtilityBills.jsx';
import RecordPaymentForm from './RecordPaymentForm.jsx';
import { useViewFocus } from '../../../core/useViewFocus.js';

export default function BatchBilling({ vm }) {
  const { csvImportOn, mailProgress, listsError, loadBatchesAndBills, batches, mailingBatchId, handleMailBatch, paymentBill } = vm;
  // The form opens below every bill in the list, so go to it, and back to the bill afterwards.
  const paymentHeadingRef = useViewFocus(paymentBill?.id);
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: '1.25rem' }}>
      <h1 style={{ margin: 0 }}>Meter Reader &amp; Billing</h1>
          {csvImportOn && <CsvUploadForm vm={vm} />}

      {mailProgress && <p role="status" style={{ margin: 0 }}>{mailProgress}</p>}
      {listsError && (
        <div className="error-msg" role="alert">
          {listsError} <button type="button" className="btn sm" onClick={loadBatchesAndBills}>Try again</button>
        </div>
      )}

          {batches.length > 0 && (
            <StatementBatches batches={batches} mailingBatchId={mailingBatchId} handleMailBatch={handleMailBatch} />
          )}
          <UtilityBills vm={vm} />
          {paymentBill && <RecordPaymentForm vm={vm} headingRef={paymentHeadingRef} />}
    </div>
  );
}
