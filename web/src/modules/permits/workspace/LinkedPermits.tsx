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
import { useWatch } from 'react-hook-form';
import Tag from '../../../core/Tag.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import { api } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { LinkedPermit as Link, PermitDetail } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';
import WordOptions from '../../../core/WordOptions.jsx';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

const DIRECTIONS: Record<string, string> = { prerequisite: 'Prerequisite (Must Approve First)', enables: 'Enables Follow-Up Permit' };

type Candidates = Pick<PermitDetail, 'id' | 'permit_number' | 'permit_type_name' | 'property_address' | 'status'>[];

interface Panel {
  permit: PermitDetail; within: string; linkCandidates: Candidates; onUpdated: (permit: PermitDetail) => void;
}

function LinkedPermit({ lp, busy, onUnlink }: { lp: Link; busy: boolean; onUnlink: () => void }) {
  const dirLabel = DIRECTIONS[lp.direction] || 'Related Project Permit';
  return (
    <div
      key={lp.link_id}
      className="item-row"
    >
      <div>
        <Tag className="tag">{dirLabel}</Tag>
        <strong>{lp.permit_number}</strong> — {lp.permit_type_name}{lp.permit_use_name ? ` (${lp.permit_use_name})` : ''}{' '}
        <StatusBadge kind="permit_status" status={lp.status} />
        {lp.project_name && <span className="muted"> · {lp.project_name}</span>}
      </div>
      <BusyButton
        type="button"
        className="btn sm danger"
        busy={busy}
        aria-label={`Unlink permit ${lp.permit_number}`}
        onClick={onUnlink}
      >
        Unlink
      </BusyButton>
    </div>
  );
}

function LinkForm({ permit, within, linkCandidates, onUpdated }: Panel) {
  const showToast = useToast();
  const [blank, setBlank] = useState({ relationship: 'enabled_by', related_permit_id: '' });
  const form = useAppForm({
    values: blank,
    record: permit.id,
    blankAfter: true,
    within,
    send: async ({ related_permit_id, relationship }) => (related_permit_id ? api<PermitDetailOut>(`/api/permits/${permit.id}/links`, {
      method: 'POST',
      body: JSON.stringify({ related_permit_id: Number(related_permit_id), relationship }),
    }) : NOT_SENT),
    done: (updated, { relationship }) => {
      setBlank({ relationship, related_permit_id: '' });
      onUpdated(updated);
      showToast('Permits linked', 'ok');
    },
  });
  const chosen = useWatch({ control: form.control, name: 'related_permit_id' });
  return (
    <Form of={form} className="row inline-entry">
      <div className="field field-wide">
        <label htmlFor="permitdetailworkspace-relationship">Relationship</label>
        <select id="permitdetailworkspace-relationship" {...form.register('relationship')}>
          <WordOptions kind="permit_link" />
        </select>
      </div>
      <div className="field field-wide">
        <label htmlFor="permitdetailworkspace-select-permit">Select Permit</label>
        <select id="permitdetailworkspace-select-permit" {...form.register('related_permit_id')}>
          <option value="">Choose a permit...</option>
          {linkCandidates.map((c) => (
            <option key={c.id} value={String(c.id)}>
              {c.permit_number} — {c.permit_type_name} ({inWords('permit_status', c.status)}){c.property_address ? ` @ ${c.property_address}` : ''}
            </option>
          ))}
        </select>
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy || !chosen}>
        + Link Permit
      </BusyButton>
    </Form>
  );
}

export default function LinkedPermits(props: Panel) {
  const { permit, onUpdated } = props;
  const showToast = useToast();
  const [busy, setBusy] = useState(false);
  const unlink = async (linkId: number) => {
    setBusy(true);
    try {
      onUpdated(await api<PermitDetailOut>(`/api/permits/${permit.id}/links/${linkId}`, { method: 'DELETE' }));
      showToast('Link removed', 'ok');
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <details open={(permit.linked_permits || []).length > 0} className="divided-section">
      <summary className="disclosure-summary">
        Linked &amp; Prerequisite Permits ({(permit.linked_permits || []).length})
      </summary>
      {(permit.linked_permits || []).length === 0 ? (
        <p className="muted card-intro">
          No linked permits yet. Link a prerequisite (e.g., Variance) or a follow-up permit for this project.
        </p>
      ) : (
        <div className="item-stack">
          {(permit.linked_permits || []).map((lp) => (
            <LinkedPermit key={lp.link_id} lp={lp} busy={busy} onUnlink={() => unlink(lp.link_id)} />
          ))}
        </div>
      )}

      <LinkForm {...props} />
    </details>
  );
}
