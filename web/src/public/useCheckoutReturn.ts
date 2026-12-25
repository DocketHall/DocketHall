/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useEffect, useState } from 'react';
import { publicJson } from './publicJson.js';
import { publicData } from '../core/publicRequest.js';
import { replaceUrl } from '../core/router.js';

// core/router.js has no types yet, so its `state` reads as always null.
const replaceWith = replaceUrl as (url: string, state: object | null) => void;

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
    if (verify && params.get('payment') === 'success' && sid) {
      publicJson('/api/payments/verify-session', { method: 'POST', body: JSON.stringify({ session_id: sid }) })
        .then((res) => {
          setPayMsg(res?.paid
            ? { text: 'Payment received! Thank you.', isError: false }
            : { text: 'Your payment is still being processed. Check the status again in a few minutes.', isError: false });
          replaceWith(window.location.pathname + window.location.hash, {});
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
