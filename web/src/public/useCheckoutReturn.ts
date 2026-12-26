/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useEffect, useState } from 'react';
import { publicJson } from './publicJson.js';
import { publicData } from '../core/publicRequest.js';
import { replaceUrl } from '../core/router.js';
import { PAYMENT_NOT_APPLIED } from '../core/paymentMessages.js';

/**
 * Whether card payments are on, and, on a return from checkout, what happened to the payment.
 * @param verify false where an enclosing page already looks the payment up
 */
export function useCheckoutReturn(verify = true) {
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);
  const [paymentChecks, setPaymentChecks] = useState(0);
  const [payMsg, setPayMsg] = useState({ text: '', isError: false });

  useEffect(() => {
    publicData('/api/payments/config', {})
      .then((d) => setPaymentsEnabled(Boolean(d?.enabled)))
      .catch(() => {});
    const params = new URLSearchParams(window.location.search);
    const sid = params.get('session_id');
    if (verify && params.get('payment') === 'cancelled') {
      setPayMsg({ text: 'You left the payment page without paying, so nothing was charged.', isError: false });
      replaceUrl(window.location.pathname + window.location.hash, {});
    }
    if (verify && params.get('payment') === 'success' && sid) {
      publicJson('/api/payments/verify-session', { method: 'POST', body: JSON.stringify({ session_id: sid }) })
        .then((res) => {
          if (res?.paid && res.credited === false) setPayMsg({ text: PAYMENT_NOT_APPLIED, isError: true });
          else {
            setPayMsg(res?.paid
              ? { text: res.reference ? `Payment received for ${res.reference}. Thank you.` : 'Payment received! Thank you.', isError: false }
              : { text: 'Your payment is still being processed. Check the status again in a few minutes.', isError: false });
          }
          replaceUrl(window.location.pathname + window.location.hash, {});
        })
        .catch(() => setPayMsg({
          text: 'We could not confirm your payment yet. Reload this page to check again before paying a second time.',
          isError: true,
        }))
        .finally(() => setPaymentChecks((n) => n + 1));
    }
  }, [verify]);

  return { paymentsEnabled, paymentChecks, payMsg };
}
