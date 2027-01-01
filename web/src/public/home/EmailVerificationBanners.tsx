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
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { keepForAfterSignIn } from './emailedCode.js';
import type { EmailVerification } from './useEmailVerification.js';
import type { AuthModalState, PublicUser } from '../types.js';

export default function EmailVerificationBanners({ verification, me, setAuthModal }: {
  verification: EmailVerification;
  me: PublicUser | null | undefined;
  setAuthModal: (state: AuthModalState) => void;
}) {
  const { verifyBanner, setVerifyBanner, verifyToken, setVerifyToken, verifyBusy, confirmEmail } = verification;
  const keepRef = useKeepFocus(); // the question goes when it is answered
  return (
    <div ref={keepRef}>
      {verifyToken && me !== undefined && (
        <section
          aria-label="Confirm your email address"
          className="banner show tone-info box-info wraps gap-around"
        >
          <span>
            {me
              ? <>The link you opened confirms an email address. Confirm it for the account <strong>{me.username}</strong>? Only confirm if this is your account.</>
              : 'To confirm your email address, sign in to the account you created. If you did not create one, you can ignore the email.'}
          </span>
          <span className="inline-group">
            {me ? (
              <BusyButton className="btn sm primary" busy={verifyBusy} onClick={confirmEmail}>
                {verifyBusy ? 'Confirming…' : 'Confirm email address'}
              </BusyButton>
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
          className={`banner show wraps gap-around ${verifyBanner.ok ? 'box-success text-success' : 'box-error text-error'}`}
        >
          <span>{verifyBanner.text}</span>
          <button type="button" className="btn sm" onClick={() => setVerifyBanner(null)}>
            Dismiss
          </button>
        </div>
      )}
    </div>
  );
}
