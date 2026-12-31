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
import { useFeature } from '../../../core/features.js';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import PlanningFacts from './PlanningFacts.jsx';
import PlanningForm from './PlanningForm.jsx';
import StatutoryClock from './StatutoryClock.jsx';
import { buildPlanForm } from './planForm.js';
import type { PermitDetail } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

export default function PermitPlanningTab({ permit, isManager, onUpdated }: {
  permit: PermitDetail; isManager?: boolean; onUpdated: (permit: PermitDetail) => void;
}) {
  const [busy, setBusy] = useState(false);
  const showToast = useToast();
  const backlogOn = useFeature('agendas', 'backlog');

  return (
    <div className="card">
      <div className="between section-heading">
        <h2>Planning &amp; Zoning Case Tracking</h2>
        {isManager && backlogOn && (
          <BusyButton
            type="button"
            className="btn sm"
            busy={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/push-to-agenda`, { method: 'POST' });
                onUpdated(updated);
                showToast('Hearing item added to Agenda Backlog', 'ok');
              } catch (err) {
                showToast((err as Error).message, 'error');
              } finally {
                setBusy(false);
              }
            }}
          >
            {permit.planning_data?.agenda_backlog_id
              ? `In Agenda Backlog (#${permit.planning_data.agenda_backlog_id}) — Push Again`
              : 'Send Hearing to Agenda Backlog'}
          </BusyButton>
        )}
      </div>

      <StatutoryClock clock={permit.statutory_clock} isManager={isManager} />

      {isManager ? <PlanningForm permit={permit} onUpdated={onUpdated} /> : <PlanningFacts plan={buildPlanForm(permit)} />}
    </div>
  );
}
