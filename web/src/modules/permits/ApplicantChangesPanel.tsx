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

import { useNavigate } from 'react-router';
import React, { useState } from 'react';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { useToast } from '../../core/toast.jsx';
import type { PermitDetail } from './detailTypes.js';
import type { PermitDetailOut } from '../../core/apiTypes/index.js';

/** Shows an applicant what the city asked them to change, and lets them edit and send it back. */
interface ApplicantChangesPanelProps {
  permit: Pick<PermitDetail, 'id' | 'review_notes'>;
  onUpdated: (permit: PermitDetailOut) => void;
  onOpenDocuments: () => void;
}

export default function ApplicantChangesPanel({ permit, onUpdated, onOpenDocuments }: ApplicantChangesPanelProps) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const showToast = useToast();
  return (
    <section className="card box-warn" aria-label="Changes needed">
      <strong>The city needs changes before it can continue.</strong>
      <div className="gap-around keep-lines">
        {permit.review_notes || 'See the messages on this permit for details.'}
      </div>
      <FormError error={error} />
      <div className="actions">
        <button
          type="button"
          className="btn sm primary"
          onClick={() => {
            sessionStorage.setItem('dockethall_permit_draft_id', String(permit.id));
            void navigate('/app/permits-apply');
          }}
        >
          Edit Application
        </button>
        <button type="button" className="btn sm" onClick={onOpenDocuments}>Add Documents</button>
        <BusyButton
          type="button"
          className="btn sm"
          busy={busy}
          onClick={async () => {
            setBusy(true);
            setError(null);
            try {
              onUpdated(await api<PermitDetailOut>(`/api/permits/${permit.id}/resubmit`, { method: 'POST' }));
              showToast('Sent back to the city for review', 'ok');
            } catch (err) {
              setError(err);
              setBusy(false);
            }
          }}
        >
          Send Back to City
        </BusyButton>
      </div>
      <p className="muted subtitle">
        Before you send it back, change an answer, add a document, or send the city a message on this permit.
        Review does not continue until you send it back.
      </p>
    </section>
  );
}
