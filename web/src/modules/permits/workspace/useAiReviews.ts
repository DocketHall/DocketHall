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

import { useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import type { PermitDetail } from '../detailTypes.js';
import type { AiStateOut, EvaluationOut } from '../../../core/apiTypes/index.js';

export type CheckType = 'completeness' | 'code_check';

const AI_OFF: AiStateOut = { enabled: false, configured: false, checks: { completeness: true, code_check: true }, reviews: [], up_to_date: { completeness: false, code_check: false } };

/** The AI reviews of the permit, for managers. An extra: without an answer it stays hidden. */
export function useAiReviews(permit: PermitDetail) {
  const showToast = useToast();
  const { data, error, change } = useApi<AiStateOut>(`/api/ai/permits/${permit.id}/reviews`);
  const [aiError, setAiError] = useState('');
  const [aiBusy, setAiBusy] = useState('');
  useEffect(() => setAiError(''), [permit]);

  const setAiState = (next: (now: AiStateOut) => AiStateOut) => change((now) => next({ ...AI_OFF, ...now }));

  function applyResult(checkType: CheckType, label: string, res: EvaluationOut | null) {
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

  const runCheck = async (checkType: CheckType) => {
    const label = checkType === 'completeness' ? 'completeness check' : 'City Code check';
    setAiBusy(checkType);
    setAiError('');
    try {
      const res = await api<EvaluationOut>(`/api/ai/permits/${permit.id}/evaluate`, {
        method: 'POST',
        body: JSON.stringify({ check_type: checkType }),
      });
      applyResult(checkType, label, res);
    } catch (err) {
      const msg = (err as Error).message || `AI ${label} failed`;
      setAiError(msg);
      showToast(msg, 'error');
    } finally {
      setAiBusy('');
    }
  };

  return { aiState: data && !error ? { ...AI_OFF, ...data } : AI_OFF, aiError, aiBusy, runCheck };
}
