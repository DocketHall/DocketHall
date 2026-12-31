/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { useEffect, useState } from 'react';
import { publicFetch } from '../core/publicFetch.js';
import { usePaymentConfig } from './usePaymentConfig.js';
import { useSetQuery } from '../core/address.js';
import { PAYMENT_NOT_APPLIED } from '../core/paymentMessages.js';
import type { VerifySessionOut } from '../core/apiTypes/index.js';

/**
 * Whether card payments are on, and, on a return from checkout, what happened to the payment.
 * @param verify false where an enclosing page already looks the payment up
 */
export function useCheckoutReturn(verify = true) {
  const config = usePaymentConfig();
  const setQuery = useSetQuery();
  const [paymentChecks, setPaymentChecks] = useState(0);
  const [payMsg, setPayMsg] = useState({ text: '', isError: false });

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const sid = params.get('session_id');
    if (verify && params.get('payment') === 'cancelled') {
      setPayMsg({ text: 'You left the payment page without paying, so nothing was charged.', isError: false });
      setQuery({ payment: '', session_id: '' });
    }
    if (verify && params.get('payment') === 'success' && sid) {
      publicFetch<VerifySessionOut>('/api/payments/verify-session', { body: { session_id: sid }, saves: false })
        .then((res) => {
          if (res?.paid && res.credited === false) setPayMsg({ text: PAYMENT_NOT_APPLIED, isError: true });
          else {
            setPayMsg(res?.paid
              ? { text: res.reference ? `Payment received for ${res.reference}. Thank you.` : 'Payment received! Thank you.', isError: false }
              : { text: 'Your payment is still being processed. Check the status again in a few minutes.', isError: false });
          }
          setQuery({ payment: '', session_id: '' });
        })
        .catch(() => setPayMsg({
          text: 'We could not confirm your payment yet. Reload this page to check again before paying a second time.',
          isError: true,
        }))
        .finally(() => setPaymentChecks((n) => n + 1));
    }
  }, [verify, setQuery]);

  return { config, paymentsEnabled: config.paymentsEnabled, paymentChecks, payMsg };
}
