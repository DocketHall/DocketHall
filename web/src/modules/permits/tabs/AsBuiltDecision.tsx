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

import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';
import type { PermitDetail } from '../detailTypes.js';

interface Card { permit: PermitDetail; onUpdated: (permit: PermitDetail) => void }

const decided = (permit: PermitDetail) => {
  if (permit.as_built_undecided) return 'Not decided yet.';
  return permit.requires_as_built ? 'This project needs an as-built drawing before the permit is closed.' : 'This project needs no as-built drawing.';
};

function DecisionForm({ permit, onUpdated }: Card) {
  const showToast = useToast();
  const form = useAppForm({
    values: { met: permit.as_built_criteria_met },
    record: permit.id,
    send: ({ met }) => api<PermitDetailOut>(`/api/permits/${permit.id}/as-built/criteria`, { method: 'PUT', body: JSON.stringify({ met }) }),
    done: (updated) => {
      onUpdated(updated);
      showToast('As-built decision saved', 'ok');
    },
  });
  const choices = [...new Set([...permit.as_built_criteria, ...permit.as_built_criteria_met])];
  return (
    <Form of={form} className="form-stack">
      <fieldset>
        <legend>Check each one that the project meets. Check none if it needs no drawing.</legend>
        {choices.map((criterion) => (
          <label key={criterion} className="check-label">
            <input type="checkbox" value={criterion} {...form.register('met')} />
            {criterion}
          </label>
        ))}
      </fieldset>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Save As-Built Decision</BusyButton>
      </div>
    </Form>
  );
}

/** Which of the city's criteria the project meets, and so whether it needs an as-built drawing. */
export default function AsBuiltDecision({ permit, isManager, onUpdated }: Card & { isManager?: boolean }) {
  return (
    <div className="card">
      <h2>As-Built Drawing</h2>
      <p>{decided(permit)}</p>
      {isManager ? <DecisionForm permit={permit} onUpdated={onUpdated} /> : permit.as_built_criteria_met.length > 0 && (
        <ul>{permit.as_built_criteria_met.map((criterion) => <li key={criterion}>{criterion}</li>)}</ul>
      )}
    </div>
  );
}
