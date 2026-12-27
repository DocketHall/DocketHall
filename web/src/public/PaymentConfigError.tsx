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
import LoadError from '../core/LoadError.jsx';
import type { PaymentConfigLoad } from './usePaymentConfig.js';

/** Why there is no button to pay, when the site could not read whether there should be one. */
export default function PaymentConfigError({ config }: { config: PaymentConfigLoad }) {
  return config.loadError ? <LoadError what="Online payment" onRetry={config.reload} /> : null;
}
