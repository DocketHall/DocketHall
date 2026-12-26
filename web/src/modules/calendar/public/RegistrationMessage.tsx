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
import { shownFee } from '../../../core/money.js';
import type { Ref } from 'react';
import type { PublicRegistration } from '../types.js';

/** The result of registering or confirming, with the fee button when one can be paid. */
/** What to say about registering or confirming. */
export interface RegistrationNotice {
  isError: boolean;
  text: string;
  /** Shown by the form, not above the list. */
  field?: boolean;
  error?: unknown;
  takeFocus?: boolean;
}

export default function RegistrationMessage({ msgRef, regMsg, lastReg, showPay, paying, startPayment }: {
  msgRef: Ref<HTMLDivElement>;
  regMsg: RegistrationNotice;
  lastReg: PublicRegistration | null;
  showPay: boolean | number | null | undefined;
  paying: boolean;
  startPayment: (registration: PublicRegistration) => void;
}) {
  return (
    <div
      ref={msgRef}
      tabIndex={-1}
      role={regMsg.isError ? 'alert' : 'status'}
      style={{
        marginBottom: '.75rem',
        padding: '.65rem .85rem',
        borderRadius: '8px',
        border: `1px solid ${regMsg.isError ? 'var(--cd-red-600)' : 'var(--cd-green-600)'}`,
        background: regMsg.isError ? 'var(--cd-red-50)' : 'var(--cd-green-50)',
        color: regMsg.isError ? 'var(--cd-red-800)' : 'var(--cd-green-800)',
        fontSize: '.9rem',
      }}
    >
      <div>{regMsg.text}</div>
      {showPay && (
        <button
          type="button"
          className="btn sm primary gap-above-sm"
          aria-disabled={paying || undefined}
          onClick={() => { if (!paying) startPayment(lastReg!); }}
        >
          {paying ? 'Redirecting…' : `Pay Registration Fee (${shownFee(lastReg!.fee_amount)})`}
        </button>
      )}
    </div>
  );
}
