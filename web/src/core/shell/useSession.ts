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

import { useCallback, useEffect, useState } from 'react';
import type { ShowToast } from '../toast.jsx';
import type { RefObject } from 'react';
import { api } from '../api.js';
import { replaceUrl } from '../router.js';
import { PAYMENT_NOT_APPLIED } from '../paymentMessages.js';
import type { SessionExtendedOut, VerifySessionOut } from '../apiTypes/index.js';

// Confirm a Stripe payment once, whichever section the resident returns to.
function usePaymentConfirmation(showToast: ShowToast) {
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const sid = params.get('session_id');
    if (params.get('payment') !== 'success' || !sid) return;
    api<VerifySessionOut>('/api/payments/verify-session', { method: 'POST', body: JSON.stringify({ session_id: sid }) })
      .then((res) => {
        if (res?.paid && res.credited === false) showToast(PAYMENT_NOT_APPLIED, 'error');
        else {
          showToast(
            res?.paid ? 'Payment received. Thank you!' : 'Your payment is still processing. This page will show it as paid once it clears.',
            res?.paid ? 'ok' : 'warning',
          );
        }
        window.dispatchEvent(new CustomEvent('dockethall:payment-verified', { detail: res }));
        const rest = new URLSearchParams(location.search);
        rest.delete('payment');
        rest.delete('session_id');
        const qs = rest.toString();
        replaceUrl(`${location.pathname}${qs ? `?${qs}` : ''}`);
      })
      .catch(() => showToast('We could not confirm your payment yet. If you were charged, please do not pay again; contact the city.', 'error'));
  }, [showToast]);
}

/** How long before the end the warning shows. */
const WARN_MS = 5 * 60 * 1000;

/** The session's end: warning before it, extending it, and noticing when it has passed. */
export function useSession({ sessionExpiresAt, setSessionExpiresAt, mainRef, showToast }: {
  sessionExpiresAt: string | null;
  setSessionExpiresAt: (expiresAt: string) => void;
  mainRef: RefObject<HTMLElement | null>;
  showToast: ShowToast;
}) {
  const [sessionExpired, setSessionExpired] = useState(false);
  const [sessionWarnMinutes, setSessionWarnMinutes] = useState<number | null>(null);
  const [extendingSession, setExtendingSession] = useState(false);
  // The end time that asking for more could not move far enough: the session is at its longest life.
  const [cappedExpiry, setCappedExpiry] = useState<string | null>(null);

  useEffect(() => {
    const onExpired = () => setSessionExpired(true);
    window.addEventListener('dockethall:session-expired', onExpired);
    return () => window.removeEventListener('dockethall:session-expired', onExpired);
  }, []);

  usePaymentConfirmation(showToast);

  useEffect(() => {
    if (!sessionExpiresAt) {
      setSessionWarnMinutes(null);
      return undefined;
    }
    const checkExpiry = () => {
      const expMs = Date.parse(sessionExpiresAt);
      if (!Number.isFinite(expMs)) {
        setSessionWarnMinutes(null);
        return;
      }
      const remainingMs = expMs - Date.now();
      if (remainingMs > 0 && remainingMs <= WARN_MS) {
        setSessionWarnMinutes(Math.max(1, Math.ceil(remainingMs / 60000)));
      } else {
        setSessionWarnMinutes(null);
      }
    };
    checkExpiry();
    const timer = window.setInterval(checkExpiry, 30000);
    return () => window.clearInterval(timer);
  }, [sessionExpiresAt]);

  const handleExtendSession = useCallback(async () => {
    setExtendingSession(true);
    try {
      const res = await api<SessionExtendedOut>('/api/session/extend', { method: 'POST' });
      const expiresAt: string | undefined = res?.session_expires_at;
      if (expiresAt) setSessionExpiresAt(expiresAt);
      // The button that was just pressed is about to go, with or without its banner.
      if (document.activeElement?.closest?.('.session-banners')) mainRef.current?.focus();
      // An end still inside the warning time means the server has no more time to give. The banner says so.
      if (expiresAt && Date.parse(expiresAt) - Date.now() <= WARN_MS) {
        setCappedExpiry(expiresAt);
        return;
      }
      setSessionWarnMinutes(null);
      showToast('Session extended.', 'ok');
    } catch (err) {
      showToast((err as Error).message || 'Could not extend session.', 'error');
    } finally {
      setExtendingSession(false);
    }
  }, [showToast, mainRef, setSessionExpiresAt]);

  const sessionCapped = cappedExpiry !== null && cappedExpiry === sessionExpiresAt;

  return { sessionExpired, sessionWarnMinutes, sessionCapped, extendingSession, handleExtendSession };
}
