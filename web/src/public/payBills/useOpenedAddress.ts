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

import { useEffect, useRef, useState } from 'react';
import { publicData, publicRequest } from '../../core/publicRequest.js';
import { replaceUrl } from '../../core/router.js';
import { PAYMENT_NOT_APPLIED } from '../../core/paymentMessages.js';

/**
 * Loads the payment settings, confirms a return from the payment page, and opens the bill named in the address.
 * Only for the address the page was opened with: `opened` keeps a new `openNamedBill` from starting it over.
 */
export function useOpenedAddress({ openNamedBill, setPayMsg, setPayErr }: {
  openNamedBill: (ref: string) => Promise<void>;
  setPayMsg: (message: string) => void;
  setPayErr: (message: string) => void;
}) {
  const [paymentsEnabled, setPaymentsEnabled] = useState(false);
  const [externalPaymentUrl, setExternalPaymentUrl] = useState('');
  const opened = useRef(false);

  useEffect(() => {
    if (opened.current) return;
    opened.current = true;
    publicData('/api/payments/config', {})
      .then((d) => {
        setPaymentsEnabled(Boolean(d?.enabled));
        setExternalPaymentUrl(String(d?.external_payment_url || '').trim());
      })
      .catch(() => {});
    const params = new URLSearchParams(window.location.search);
    const sid = params.get('session_id');
    const ref = (params.get('ref') || '').trim();
    let paymentChecked = Promise.resolve();
    if (params.get('payment') === 'success' && sid) {
      paymentChecked = publicRequest('/api/payments/verify-session', { method: 'POST', json: { session_id: sid } })
        .then((r) => {
          if (!r.ok) throw new Error('Not confirmed');
          return r.json();
        })
        .then((res) => {
          if (res?.paid && res.credited === false) setPayErr(PAYMENT_NOT_APPLIED);
          else {
            setPayMsg(res?.paid
              ? 'Payment received. Thank you!'
              : 'Your payment is still processing. Your balance will update once it clears.');
          }
          const rest = new URLSearchParams(window.location.search);
          rest.delete('payment');
          rest.delete('session_id');
          const qs = rest.toString();
          replaceUrl(`${window.location.pathname}${qs ? `?${qs}` : ''}${window.location.hash}`, window.history.state);
        })
        .catch(() => setPayErr('We could not confirm your payment yet. If you were charged, please do not pay again; contact the city.'));
    }
    // Afterwards, so that the bill shows what was just paid.
    if (ref) paymentChecked.then(() => openNamedBill(ref));
  }, [openNamedBill, setPayMsg, setPayErr]);

  return { paymentsEnabled, externalPaymentUrl };
}
