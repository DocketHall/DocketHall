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

import React from 'react';
import { keepForAfterSignIn } from './emailedCode.js';

export default function EmailVerificationBanners({ verification, me, setAuthModal }) {
  const { verifyBanner, setVerifyBanner, verifyToken, setVerifyToken, verifyBusy, confirmEmail } = verification;
  return (
    <>
      {verifyToken && me !== undefined && (
        <section
          aria-label="Confirm your email address"
          style={{
            maxWidth: 1180,
            margin: '1rem auto 0',
            padding: '.75rem 1rem',
            borderRadius: 8,
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '.75rem',
            background: 'var(--cd-blue-50)',
            color: 'var(--cd-blue-900)',
            border: '1px solid var(--cd-blue-300)',
          }}
        >
          <span>
            {me
              ? <>Confirm {me.email ? <strong>{me.email}</strong> : 'your email address'} for the account <strong>{me.username}</strong>? Only confirm if this is your account.</>
              : 'To confirm your email address, sign in to the account you created. If you did not create one, you can ignore the email.'}
          </span>
          <span style={{ display: 'flex', gap: '.5rem' }}>
            {me ? (
              <button type="button" className="btn sm primary" disabled={verifyBusy} onClick={confirmEmail}>
                {verifyBusy ? 'Confirming…' : 'Confirm email address'}
              </button>
            ) : (
              <button
                type="button"
                className="btn sm primary"
                onClick={() => setAuthModal({
                  open: true,
                  register: false,
                  resetToken: '',
                  nextUrl: keepForAfterSignIn(verifyToken),
                  reason: 'Sign in to confirm your email address.',
                })}
              >
                Sign in
              </button>
            )}
            <button type="button" className="btn sm" onClick={() => setVerifyToken('')}>Not now</button>
          </span>
        </section>
      )}
      {verifyBanner && (
        <div
          role={verifyBanner.ok ? 'status' : 'alert'}
          style={{
            maxWidth: 'var(--cd-container-max, 1200px)',
            margin: '1rem auto 0',
            padding: '.75rem 1rem',
            borderRadius: 8,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '.75rem',
            background: verifyBanner.ok ? 'var(--cd-green-100)' : 'var(--cd-red-100)',
            color: verifyBanner.ok ? 'var(--cd-green-800)' : 'var(--cd-red-800)',
            border: `1px solid ${verifyBanner.ok ? 'var(--cd-green-300)' : 'var(--cd-red-300)'}`,
          }}
        >
          <span>{verifyBanner.text}</span>
          <button type="button" className="btn sm" onClick={() => setVerifyBanner(null)}>
            Dismiss
          </button>
        </div>
      )}
    </>
  );
}
