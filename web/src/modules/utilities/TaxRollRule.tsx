/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 */

import React from 'react';
import { formatMoney } from '../../core/api.js';
import type { UtilitySettings } from './types.js';

/** Which balances go on the tax roll, in the city's own settings. */
export default function TaxRollRule({ settings }: { settings: UtilitySettings | null }) {
  return (
    <p className="muted subtitle">
      Unpaid utility balances over {settings ? `${formatMoney(Number(settings.tax_cert_min_balance || 0))}` : 'the minimum set by the city'}
      {settings?.tax_cert_county_name ? ` for ${settings.tax_cert_county_name}` : ''}.
      {Number(settings?.tax_cert_admin_fee || 0) > 0 ? ` Includes ${formatMoney(Number(settings!.tax_cert_admin_fee))} admin fee per account.` : ''}
    </p>
  );
}
