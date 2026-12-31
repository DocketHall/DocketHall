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

import { useSettled } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { projectValueProblem } from '../permitFees.js';
import type { PermitType, PermitUse } from '../detailTypes.js';
import type { UsePriceOut } from '../../../core/apiTypes/index.js';

const WAIT_MS = 400;

/** The fee for the project value typed so far, worked out by the server as when the application is sent. "" when the value sets no fee. */
export function usePriceForValue(type: PermitType | null | undefined, use: PermitUse | null | undefined, value: string) {
  const typed = value.trim();
  const url = type?.pricing_mode === 'valuation' && use && typed && !projectValueProblem(typed)
    ? `/api/permits/uses/${use.id}/price?estimated_value=${encodeURIComponent(typed)}` : null;
  const settled = useSettled(url, WAIT_MS);
  // Without an answer the summary keeps the general wording, and the fee is worked out when the application is sent.
  const { data } = useApi<UsePriceOut>(url === settled ? url : null);
  return data?.fee_text ?? '';
}
