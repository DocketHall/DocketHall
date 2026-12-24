/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';

export default function RecordPaymentForm({ vm, headingRef }) {
  const { handleRecordPayment, recordError, paymentBill, payAmount, setPayAmount, payMethod, setPayMethod, payRef, setPayRef, recordingPayment, setPaymentBill } = vm;
  return (
    <form onSubmit={handleRecordPayment} className="card u-p-100 u-display-grid u-gap-75 u-border-2px-solid-primary">
      <FormError error={recordError} />
      <h2 ref={headingRef} tabIndex={-1} className="u-m-0">Record Payment — {paymentBill.reference_number} ({paymentBill.account_number})</h2>
      <div className="u-display-grid u-cols-repeat-auto-fit-minmax-180px-1fr u-gap-75">
        <label className="field"><span>Amount ($)<RequiredMark /></span><input name="payment_amount" required maxLength={32} value={payAmount} onChange={(e) => setPayAmount(e.target.value)} /></label>
        <label className="field">
          <span>Method</span>
          <select value={payMethod} onChange={(e) => setPayMethod(e.target.value)}>
            <option value="check">Check</option>
            <option value="ach">ACH / Direct Withdrawal</option>
            <option value="cash">Cash</option>
            <option value="card">Card (Counter)</option>
          </select>
        </label>
        <label className="field"><span>Check / Reference #</span><input name="payment_ref" maxLength={128} value={payRef} onChange={(e) => setPayRef(e.target.value)} /></label>
      </div>
      <div className="u-display-flex u-gap-50">
        <BusyButton type="submit" className="btn primary" busy={recordingPayment}>
          {recordingPayment ? 'Saving…' : 'Confirm Payment'}
        </BusyButton>
        <button type="button" className="btn" onClick={() => setPaymentBill(null)}>
          Cancel
        </button>
      </div>
    </form>
  );
}
