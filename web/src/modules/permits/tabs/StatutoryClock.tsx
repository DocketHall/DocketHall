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
import { formatDateOnly } from '../../../core/api.js';
import type { StatutoryClockData } from '../detailTypes.js';
import { counted } from '../../../core/words.js';

/** Where the case stands against the deadline state law gives the city to decide it. */
export default function StatutoryClock({ clock, isManager }: { clock?: StatutoryClockData; isManager?: boolean }) {
  const sc: Partial<StatutoryClockData> = clock || {};
  const badgeBg = sc.urgency === 'overdue' ? 'var(--cd-red-50)' : (sc.urgency === 'warning' ? 'var(--cd-amber-50)' : (sc.urgency === 'completed' || sc.urgency === 'ok' ? 'var(--cd-green-50)' : 'var(--cd-slate-50)'));
  const badgeBorder = sc.urgency === 'overdue' ? 'var(--cd-red-300)' : (sc.urgency === 'warning' ? 'var(--cd-amber-300)' : 'var(--cd-slate-300)');

  return (
    <div className="panel box-pad gap-below" style={{ borderColor: badgeBorder, background: badgeBg }}>
      <strong>Statutory Review Clock: </strong>
      {!sc.started ? (
        <span className="muted">
          {isManager
            ? 'Not started — set the Application Complete Date below to start the 60-day statutory review clock.'
            : 'Not started — city staff will start the 60-day statutory review clock once the application is marked complete.'}
        </span>
      ) : (
        <span>
          <strong>{sc.statutory_days}-Day Rule</strong> · Due <strong>{formatDateOnly(sc.deadline_date)}</strong> ·{' '}
          {sc.urgency === 'completed'
            ? 'Decision Completed'
            : sc.days_remaining! < 0
              ? <span className="text-error strong">OVERDUE by {counted(Math.abs(sc.days_remaining!), 'day')}</span>
              : `${counted(sc.days_remaining!, 'day')} remaining`}
        </span>
      )}
    </div>
  );
}
