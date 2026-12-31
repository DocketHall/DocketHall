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
import { api } from '../../../core/api.js';
import { safeHttpUrl } from '../../../core/safeUrl.js';
import type { Dispatch, SetStateAction } from 'react';
import type { PermitDetail, ShowToast } from '../detailTypes.js';
import type { AiState, CheckType } from './usePermitData.js';
import type { CheckoutOut, EvaluationOut, PermitDetailOut } from '../../../core/apiTypes/index.js';

type Evaluation = EvaluationOut;

export function usePermitActions({ permit, onUpdated, setAiState, setAiError, showToast }: {
  permit: PermitDetail; onUpdated?: (permit: PermitDetail) => void; setAiState: Dispatch<SetStateAction<AiState>>;
  setAiError: (error: string) => void; showToast: ShowToast;
}) {
  const [busy, setBusy] = useState(false);
  const [aiBusy, setAiBusy] = useState('');
  const [confirmingParcel, setConfirmingParcel] = useState(false);

  async function startPermitCheckout() {
    setBusy(true);
    try {
      const res = await api<CheckoutOut>('/api/payments/checkout', {
        method: 'POST',
        body: JSON.stringify({ item_type: 'permit', item_id: permit.id }),
      });
      const safeUrl = safeHttpUrl(res?.checkout_url);
      if (safeUrl) window.location.href = safeUrl;
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  }

  function applyAiResult(checkType: CheckType, label: string, res: Evaluation | null) {
    if (res?.review) {
      const { review } = res;
      setAiState((s) => ({
        ...s,
        reviews: s.reviews.some((r) => r.id === review.id) ? s.reviews : [review, ...s.reviews],
        up_to_date: { ...s.up_to_date, [checkType]: true },
      }));
      showToast(
        res.cached ? (res.message || `Permit has not changed since the last ${label}`) : `Saved AI ${label} to permit`,
        'ok',
      );
    } else if (res?.cached) {
      setAiState((s) => ({ ...s, up_to_date: { ...s.up_to_date, [checkType]: true } }));
      showToast(res.message || `Permit has not changed since the last ${label}`, 'ok');
    } else {
      const msg = `AI ${label} returned no output.`;
      setAiError(msg);
      showToast(msg, 'error');
    }
  }

  async function runAiEvaluation(checkType: CheckType) {
    const label = checkType === 'completeness' ? 'completeness check' : 'City Code check';
    setAiBusy(checkType);
    setAiError('');
    try {
      const res = await api<EvaluationOut>(`/api/ai/permits/${permit.id}/evaluate`, {
        method: 'POST',
        body: JSON.stringify({ check_type: checkType }),
      });
      applyAiResult(checkType, label, res);
    } catch (err) {
      const msg = (err as Error).message || `AI ${label} failed`;
      setAiError(msg);
      showToast(msg, 'error');
    } finally {
      setAiBusy('');
    }
  }

  const confirmParcel = async () => {
    setConfirmingParcel(true);
    try {
      onUpdated?.(await api<PermitDetailOut>(`/api/permits/${permit.id}`, { method: 'PATCH', body: JSON.stringify({ parcel_verified: true }) }));
      showToast('Property confirmed', 'ok');
    } catch (err) {
      showToast((err as Error).message || 'The property could not be confirmed', 'error');
    } finally {
      setConfirmingParcel(false);
    }
  };

  return { busy, setBusy, aiBusy, confirmingParcel, confirmParcel, startPermitCheckout, runAiEvaluation };
}
