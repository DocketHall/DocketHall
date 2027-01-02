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
import { api, formatDateOnly } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { useToast } from '../../../core/toast.jsx';
import AsBuiltDecision from './AsBuiltDecision.jsx';
import PermitConditions from './PermitConditions.jsx';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';
import type { AgencyApproval, PermitDetail } from '../detailTypes.js';

interface Tab { permit: PermitDetail; onUpdated: (permit: PermitDetail) => void; outsideAgencies: string[] }

const BLANK = { agency: '', is_required: true, received_on: '', approval_number: '', expires_on: '' };
const formOf = ({ agency, is_required, received_on, approval_number, expires_on }: AgencyApproval) => (
  { agency, is_required, received_on, approval_number, expires_on }
);

/** Adds an agency to the permit, or changes one that is on it. */
function ApprovalForm({ permit, approval, outsideAgencies, onUpdated, onClose }: Tab & { approval?: AgencyApproval; onClose?: () => void }) {
  const showToast = useToast();
  const url = `/api/permits/${permit.id}/agency-approvals`;
  const form = useAppForm({
    values: approval ? formOf(approval) : BLANK,
    record: approval?.id ?? permit.id,
    blankAfter: !approval,
    send: (values, { changes, opened }) => (approval
      ? api<PermitDetailOut>(`${url}/${approval.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened })
      : api<PermitDetailOut>(url, { method: 'POST', body: JSON.stringify(values) })),
    done: (updated) => {
      onUpdated(updated);
      showToast(approval ? 'Agency approval saved' : 'Agency added', 'ok');
      onClose?.();
    },
  });
  const id = (field: string) => `agency-${approval?.id ?? 'new'}-${field}`;
  const fields = Object.fromEntries(Object.keys(BLANK).map((field) => [field, id(field)]));
  return (
    <Form of={form} fields={fields} className="form-stack" aria-label={approval ? `Edit the approval of ${approval.agency}` : 'Add an agency'}>
      <div className="row">
        <Field label="Agency" className="field-wide" required>
          <input id={id('agency')} list={id('names')} maxLength={200} autoComplete="off" {...form.register('agency')} />
        </Field>
        <datalist id={id('names')}>{outsideAgencies.map((name) => <option key={name} value={name} />)}</datalist>
        <Field label="Received">
          <input id={id('received_on')} type="date" {...form.register('received_on')} />
        </Field>
        <Field label="Agency Permit Number">
          <input id={id('approval_number')} maxLength={200} {...form.register('approval_number')} />
        </Field>
        <Field label="Expires">
          <input id={id('expires_on')} type="date" {...form.register('expires_on')} />
        </Field>
      </div>
      <label className="check-label">
        <input id={id('is_required')} type="checkbox" {...form.register('is_required')} />
        Required before the permit is issued
      </label>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>{approval ? 'Save Approval' : 'Add Agency'}</BusyButton>
        {onClose && <button type="button" className="btn sm" onClick={onClose}>Cancel</button>}
      </div>
    </Form>
  );
}

function ApprovalActions({ permit, approval, onEdit, onUpdated }: Pick<Tab, 'permit' | 'onUpdated'> & { approval: AgencyApproval; onEdit: () => void }) {
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const remove = async () => {
    setBusy(true);
    try {
      onUpdated(await api<PermitDetailOut>(`/api/permits/${permit.id}/agency-approvals/${approval.id}`, { method: 'DELETE' }));
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="actions">
      <button type="button" className="btn sm" aria-label={`Edit the approval of ${approval.agency}`} onClick={onEdit}>Edit</button>
      <BusyButton type="button" className="btn sm danger" aria-label={`Remove the approval of ${approval.agency}`} busy={busy} onClick={remove}>Remove</BusyButton>
    </div>
  );
}

/** The other agencies that must approve the project, and the permit's conditions. The applicant reads the same lists. */
export default function PermitApprovalsTab({ isManager, ...tab }: Tab & { isManager?: boolean }) {
  return (
    <>
      {(isManager || (tab.permit.agency_approvals || []).length > 0) && <AgencyApprovals isManager={isManager} {...tab} />}
      {(isManager || (tab.permit.conditions || []).length > 0) && <PermitConditions isManager={isManager} permit={tab.permit} onUpdated={tab.onUpdated} />}
      {(tab.permit.as_built_criteria || []).length > 0 && <AsBuiltDecision isManager={isManager} permit={tab.permit} onUpdated={tab.onUpdated} />}
    </>
  );
}

function AgencyApprovals({ isManager, ...tab }: Tab & { isManager?: boolean }) {
  const { permit, onUpdated } = tab;
  const [editing, setEditing] = useState<number | null>(null);
  const approvals = permit.agency_approvals || [];
  return (
    <div className="card">
      <h2>Approvals of Other Agencies</h2>
      <p className="muted">
        {isManager
          ? 'The permit is held until every required approval is in. Add the approval itself under Documents.'
          : 'The city issues the permit once it has every required approval. Add the approvals you get under Documents.'}
      </p>
      {!approvals.length ? <EmptyState>No other agency has to approve this permit.</EmptyState> : (
        <div role="region" tabIndex={0} aria-label="Agency approvals" className="table-scroll">
          <DataTable aria-label="Agency approvals">
            <thead>
              <tr>
                <th scope="col">Agency</th><th scope="col">Status</th><th scope="col">Received</th><th scope="col">Agency Permit Number</th>
                {isManager && <th scope="col">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {approvals.map((approval) => (editing === approval.id ? (
                <tr key={approval.id}>
                  <td colSpan={5}><ApprovalForm {...tab} approval={approval} onClose={() => setEditing(null)} /></td>
                </tr>
              ) : (
                <tr key={approval.id}>
                  <td><strong>{approval.agency}</strong></td>
                  <td>
                    <StatusBadge kind="agency_approval" status={approval.state} />
                    {approval.is_required && approval.state !== 'received' && <span className="muted"> Required</span>}
                  </td>
                  <td>
                    {approval.received_on ? formatDateOnly(approval.received_on) : '—'}
                    {approval.expires_on && <div className="muted">Expires {formatDateOnly(approval.expires_on)}</div>}
                  </td>
                  <td>{approval.approval_number || '—'}</td>
                  {isManager && <td><ApprovalActions permit={permit} approval={approval} onEdit={() => setEditing(approval.id)} onUpdated={onUpdated} /></td>}
                </tr>
              )))}
            </tbody>
          </DataTable>
        </div>
      )}
      {isManager && <ApprovalForm {...tab} />}
    </div>
  );
}
