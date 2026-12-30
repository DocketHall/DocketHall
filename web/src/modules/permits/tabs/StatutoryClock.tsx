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
import { counted } from '../../../core/words.js';
import { timeLeft } from '../decisionDeadline.js';
import type { StatutoryClockData } from '../detailTypes.js';

const TONES: Record<string, string> = { overdue: 'red', warning: 'amber', ok: 'green', completed: 'green' };

function clockText(sc: Partial<StatutoryClockData>, isManager?: boolean) {
  if (!sc.applies) return isManager ? 'None. Set one for this permit below, or for its permit type under Permit Preferences.' : 'None for this permit.';
  // It still moves until then, so an applicant is not given a date.
  if (sc.counted_from === 'submitted' && !isManager) return `${counted(Number(sc.days_allowed), 'day')}, once the city finds the application complete.`;
  if (!sc.started) return `${counted(Number(sc.days_allowed), 'day')}, once the application is submitted.`;
  const from = sc.counted_from === 'complete' ? 'the day the application was complete' : 'the day it was submitted, until the city finds it complete';
  return `${counted(Number(sc.statutory_days), 'day')}${sc.extended ? ', extended,' : ''} from ${formatDateOnly(sc.start_date)}, ${from}.`;
}

/** Where the permit stands against the deadline to decide on it. */
export default function StatutoryClock({ clock, isManager }: { clock?: StatutoryClockData; isManager?: boolean }) {
  const sc: Partial<StatutoryClockData> = clock || {};
  const dated = sc.started && (isManager || sc.counted_from === 'complete');
  const tone = dated && TONES[sc.urgency || ''];
  return (
    <div className="panel box-pad gap-below" style={{ borderColor: `var(--cd-${tone || 'slate'}-300)`, background: `var(--cd-${tone || 'slate'}-50)` }}>
      <strong>Decision Deadline: </strong>
      {dated && (
        <>
          <strong>{formatDateOnly(sc.deadline_date)}</strong> ·{' '}
          {sc.urgency === 'completed' ? 'Decided' : <span className={sc.urgency === 'overdue' ? 'text-error strong' : ''}>{timeLeft(Number(sc.days_remaining))}</span>}
          {' · '}
        </>
      )}
      <span className="muted">{clockText(sc, isManager)}</span>
    </div>
  );
}
