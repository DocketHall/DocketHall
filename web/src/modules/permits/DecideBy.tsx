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

import { api, formatDateOnly } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import RequiredMark from '../../core/RequiredMark.jsx';
import Tag from '../../core/Tag.jsx';
import { useToast } from '../../core/toast.jsx';
import { counted } from '../../core/words.js';
import { DEADLINE_TONES, openDeadline, timeLeft } from './decisionDeadline.js';
import type { PermitDetail } from './detailTypes.js';
import type { PermitDetailOut } from '../../core/apiTypes/index.js';

type DecideByPermit = Pick<PermitDetail, 'id' | 'status' | 'statutory_clock'>;

function CompleteDateForm({ permit, within, onUpdated }: { permit: DecideByPermit; within?: string; onUpdated: (permit: PermitDetail) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { complete_date: '' },
    within,
    send: (planning_data) => api<PermitDetailOut>(`/api/permits/${permit.id}`, {
      method: 'PATCH', body: JSON.stringify({ planning_data }), opened: { planning_data: { complete_date: '' } },
    }),
    done: (updated) => {
      showToast('Complete date saved', 'ok');
      onUpdated(updated);
    },
  });
  return (
    <Form of={form} className="gap-above-sm">
      <div className="row">
        <div className="field field-sm">
          <label htmlFor="permit-complete-date">Day the application was complete<RequiredMark /></label>
          <input id="permit-complete-date" type="date" required aria-describedby="permit-complete-date-hint" {...form.register('complete_date')} />
        </div>
        <BusyButton type="submit" className="btn sm" busy={form.busy}>Save Complete Date</BusyButton>
      </div>
      <span id="permit-complete-date-hint" className="muted fine-print">
        The days to decide count from it. Until you enter it, they count from the day the application was submitted.
      </span>
    </Form>
  );
}

/** The day by which the city must decide, at the top of a permit that still waits for a decision. */
export default function DecideBy({ permit, within, onUpdated, onChange }: {
  permit: DecideByPermit; within?: string; onUpdated: (permit: PermitDetail) => void; onChange: () => void;
}) {
  const deadline = openDeadline(permit);
  if (!deadline) return null;
  const tone = DEADLINE_TONES[deadline.urgency || ''];
  return (
    <div className="gap-below-sm">
      <strong>Decide by {formatDateOnly(deadline.date)}</strong>{' '}
      <Tag tone={tone}>{timeLeft(deadline.days)}</Tag>{' '}
      <span className="muted">
        {counted(Number(deadline.statutory_days), 'day')} from {formatDateOnly(deadline.start_date)}
        {deadline.extended && ', extended'}.
      </span>{' '}
      <button type="button" className="link-btn" onClick={onChange}>Change Deadline</button>
      {deadline.counted_from === 'submitted' && <CompleteDateForm key={permit.id} permit={permit} within={within} onUpdated={onUpdated} />}
    </div>
  );
}
