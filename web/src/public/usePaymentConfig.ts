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

import { usePublicApi } from '../core/usePublicApi.js';
import type { PaymentConfigOut } from '../core/apiTypes/index.js';

export type PaymentConfigLoad = ReturnType<typeof usePaymentConfig>;

/** Whether bills can be paid on this site, or at the address of another. */
export function usePaymentConfig() {
  const { data, error, loading, reload } = usePublicApi<PaymentConfigOut>('/api/payments/config');
  return {
    paymentsEnabled: Boolean(data?.enabled), externalPaymentUrl: String(data?.external_payment_url || '').trim(),
    loading, loadError: error, reload,
  };
}
