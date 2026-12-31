/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import { useState } from 'react';
import type { FormEvent } from 'react';
import type { BillRecord } from '../componentTypes.js';
import { api } from '../api.js';
import { refresh } from '../loaded.js';
import { amountToCents, remainingCents } from '../billPayments.js';
import { withTold } from '../mailStatus.js';
import { centsToAmount } from '../money.js';
import { useToast } from '../toast.jsx';

/** The record-payment and refund dialog; `paymentBill` is the bill it is open for. */
export function useRecordPayment() {
  const showToast = useToast();
  const [paymentBill, setPaymentBill] = useState<BillRecord | null>(null);
  const [paymentMode, setPaymentMode] = useState('payment'); // 'payment' | 'refund'
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState('check');
  const [payRef, setPayRef] = useState('');
  const [refundReason, setRefundReason] = useState('');
  const [cancelDebt, setCancelDebt] = useState(false);
  const [recordingPayment, setRecordingPayment] = useState(false);

  const handleRecordPayment = (bill: BillRecord, mode = 'payment') => {
    setPaymentMode(mode);
    setPaymentBill(bill);
    setPayAmount(centsToAmount(mode === 'refund' ? amountToCents(bill.amount_paid) || amountToCents(bill.amount_due) : remainingCents(bill)));
    setCancelDebt(false);
    setPayMethod('check');
    setPayRef('');
    setRefundReason('');
  };

  const [paymentError, setPaymentError] = useState<unknown>(null);
  const submitRecordPayment = async (e: FormEvent) => {
    e.preventDefault();
    setPaymentError(null);
    if (!paymentBill) return;
    setRecordingPayment(true);
    try {
      const isRefund = paymentMode === 'refund';
      const endpoint = isRefund
        ? `/api/payments/bills/${paymentBill.id}/refund`
        : `/api/payments/bills/${paymentBill.id}/record-payment`;
      const payload = isRefund
        ? {
            refund_amount: payAmount.trim(),
            refund_method: payMethod,
            refund_ref: payRef.trim(),
            reason: refundReason.trim(),
            ...(cancelDebt && isFullRefund ? { cancel_debt: true } : {}),
          }
        : {
            payment_amount: payAmount.trim(),
            payment_method: payMethod,
            payment_ref: payRef.trim(),
          };
      const saved = await api<BillRecord>(endpoint, { method: 'POST', body: payload });
      showToast(
        isRefund
          ? `Recorded refund on ${paymentBill.reference_number}`
          : withTold(`Recorded payment on ${paymentBill.reference_number}`, saved),
        'ok',
      );
      setPaymentBill(null);
      await refresh('/api/payments');
    } catch (err) {
      setPaymentError(err);
    } finally {
      setRecordingPayment(false);
    }
  };

  const isFullRefund = !!paymentBill
    && amountToCents(payAmount) >= (amountToCents(paymentBill.amount_paid) || amountToCents(paymentBill.amount_due));

  return {
    paymentBill, setPaymentBill, paymentMode, payAmount, setPayAmount, payMethod, setPayMethod, payRef,
    setPayRef, refundReason, setRefundReason, cancelDebt, setCancelDebt, recordingPayment, paymentError,
    isFullRefund, handleRecordPayment, submitRecordPayment,
  };
}
