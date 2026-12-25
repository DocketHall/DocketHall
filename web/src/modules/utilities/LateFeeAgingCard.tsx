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
import BusyButton from '../../core/BusyButton.jsx';
import type { UtilitySettings } from './types.js';

function lateFeeRule(settings: UtilitySettings) {
  const flat = `${formatMoney(Number(settings.late_fee_flat || 0))}`;
  const pct = `${Number(settings.late_penalty_pct || 0).toFixed(2)}% of unpaid balance`;
  if (settings.late_fee_mode === 'flat') return `${flat} flat fee`;
  return settings.late_fee_mode === 'both' ? `${flat} + ${pct}` : pct;
}

/** The city's late fee rule, with the button that charges it. */
export default function LateFeeAgingCard({ settings, applyingLate, onApply }: { settings: UtilitySettings | null; applyingLate: boolean; onApply: () => void }) {
  return (
    <div className="card">
      <div className="between">
        <div>
          <h2 className="card-title">Late-Fee Aging</h2>
          <p className="muted subtitle">
            City Rule: {settings ? lateFeeRule(settings) : '—'}
            {Number(settings?.late_fee_grace_days || 0) > 0 ? ` (${settings!.late_fee_grace_days}-day grace period)` : ''}.
          </p>
        </div>
        <BusyButton type="button" className="btn primary" busy={applyingLate} onClick={onApply}>
          {applyingLate ? 'Applying…' : 'Apply Late Fees to Overdue Utility Bills'}
        </BusyButton>
      </div>
    </div>
  );
}
