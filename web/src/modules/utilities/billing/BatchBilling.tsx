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
import LoadError from '../../../core/LoadError.jsx';
import type { UtilityViewModel } from './useUtilityActions.js';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';

export default function BatchBilling({ vm }: { vm: UtilityViewModel }) {
  const { csvImportOn, mailProgress, listsError, loadBatchesAndBills, batches, mailingBatchId, handleMailBatch, emailingBatchId, handleEmailBatch, paymentBill } = vm;
  // The form opens below every bill in the list, so go to it, and back to the bill afterwards.
  const paymentHeadingRef = useViewFocus(paymentBill?.id);
  useSpokenMessage(mailProgress);
  return (
    <div className="single-column">
      <h1 className="flush">Meter Reader &amp; Billing</h1>
          {csvImportOn && <CsvUploadForm vm={vm} />}

      {mailProgress && <p className="flush">{mailProgress}</p>}
      {listsError && (
        <LoadError message={listsError} onRetry={loadBatchesAndBills} />
      )}

          {batches.length > 0 && (
            <StatementBatches batches={batches} mailingBatchId={mailingBatchId} handleMailBatch={handleMailBatch} emailingBatchId={emailingBatchId} handleEmailBatch={handleEmailBatch} />
          )}
          <UtilityBills vm={vm} />
          {paymentBill && <RecordPaymentForm vm={vm} headingRef={paymentHeadingRef} />}
    </div>
  );
}
