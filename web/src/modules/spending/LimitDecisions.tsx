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

import { useWatch } from 'react-hook-form';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useAppForm } from '../../core/form.js';
import Form from '../../core/Form.jsx';
import { formatDateOnly } from '../../core/format.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { SpendingApprovalDetailOut } from '../../core/apiTypes/index.js';
import { limitWords } from './limitWords.js';
import DecisionFields, { EMPTY_DECISION, decisionSent } from './DecisionFields.jsx';

/** Every decision about the limit, newest first. The newest one holds. */
export default function LimitDecisions({ approval, canChange }: { approval: SpendingApprovalDetailOut; canChange: boolean }) {
  return (
    <section className="card stack" aria-labelledby="spending-decisions">
      <h2 id="spending-decisions" className="card-title">Limit Decisions</h2>
      <ul className="flush">
        {approval.decisions.map((decision) => (
          <li key={decision.id}>
            <strong>{limitWords(decision)}</strong>, {formatDateOnly(decision.decided_on)}: {decision.reference}
          </li>
        ))}
      </ul>
      {canChange && <DecisionForm approval={approval} />}
    </section>
  );
}

function DecisionForm({ approval }: { approval: SpendingApprovalDetailOut }) {
  const showToast = useToast();
  const form = useAppForm({
    // The shorter limits stay as they are unless somebody changes them.
    values: { ...EMPTY_DECISION, month_limit: approval.month_limit, quarter_limit: approval.quarter_limit },
    blankAfter: true,
    send: (values) => api<SpendingApprovalDetailOut>(`/api/spending/approvals/${approval.id}/decisions`, { method: 'POST', body: JSON.stringify(decisionSent(values)) }),
    done: async () => {
      showToast('Decision recorded', 'ok');
      await refresh('/api/spending');
    },
  });
  const noLimit = useWatch({ control: form.control, name: 'no_limit' });
  return (
    <Form of={form} className="form-stack">
      <h3>Record a Change of the Limit</h3>
      <DecisionFields register={(name) => form.register(name)} noLimit={noLimit} dateLabel="Date Decided" limitLabel="New Limit" />
      <div className="form-actions">
        <BusyButton type="submit" className="btn" busy={form.busy}>Record Decision</BusyButton>
      </div>
    </Form>
  );
}
