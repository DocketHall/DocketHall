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
import { formatApiError } from '../../core/api.js';
import { publicRequest } from '../../core/publicRequest.js';

export type EmailVerification = ReturnType<typeof useEmailVerification>;

export default function useEmailVerification(emailedToken = '') {
  const [verifyBanner, setVerifyBanner] = useState<{ ok: boolean; text: string } | null>(null);
  const [verifyToken, setVerifyToken] = useState(emailedToken);
  const [verifyBusy, setVerifyBusy] = useState(false);

  async function confirmEmail() {
    setVerifyBusy(true);
    try {
      const r = await publicRequest('/api/email-verification/confirm', {
        method: 'POST',
        credentials: 'same-origin',
        json: { token: verifyToken },
      });
      const payload = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(payload, 'Your email address could not be confirmed. Please try again.'));
      setVerifyBanner({
        ok: true,
        text: `Email address ${payload?.email ? `(${payload.email}) ` : ''}verified successfully.`,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : '';
      setVerifyBanner({ ok: false, text: message || 'Your email address could not be confirmed. Please try again.' });
    } finally {
      setVerifyToken('');
      setVerifyBusy(false);
    }
  }

  return { verifyBanner, setVerifyBanner, verifyToken, setVerifyToken, verifyBusy, confirmEmail };
}
