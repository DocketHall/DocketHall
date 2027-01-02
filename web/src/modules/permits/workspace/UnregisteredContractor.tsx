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
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import { EMAIL_LENGTH } from '../../../core/contactLimits.js';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useToast } from '../../../core/toast.jsx';
import { useApi } from '../../../core/useApi.js';
import { inWords } from '../../../core/words.js';
import type { ContractorInvitationOut, ContractorMatchesOut, PermitDetailOut } from '../../../core/apiTypes/index.js';
import type { PermitDetail } from '../detailTypes.js';

function InvitationForm({ permitId, onClose }: { permitId: number; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { email: '' },
    send: (values) => api<ContractorInvitationOut>(`/api/permits/${permitId}/invite-contractor`, { method: 'POST', body: JSON.stringify(values) }),
    done: ({ told }) => { showToast(told, 'ok'); onClose(); },
  });
  return (
    <Form of={form} className="row row-end">
      <Field label="Contractor's Email" required className="field-md">
        <input autoFocus type="email" maxLength={EMAIL_LENGTH} autoComplete="off" {...form.register('email')} />
      </Field>
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Send Invitation</BusyButton>
      <button type="button" className="btn sm" onClick={onClose}>Cancel</button>
    </Form>
  );
}

/** For staff, when the contractor was typed and is not registered: what can be done about it from here. */
export default function UnregisteredContractor({ permit, onUpdated }: { permit: PermitDetail; onUpdated?: (permit: PermitDetailOut) => void }) {
  const showToast = useToast();
  const [busy, setBusy] = useState('');
  const [inviting, setInviting] = useState(false);
  const address = `/api/permits/${permit.id}`;
  // The suggestions only help: without them the other ways still work.
  const { data } = useApi<ContractorMatchesOut>(`${address}/contractor-matches`);
  const named = Boolean(permit.contractor_name && permit.contractor_license);

  const closeInvitation = () => {
    const restore = holdFocus();
    setInviting(false);
    restore();
  };

  const change = async (name: string, done: string, send: () => Promise<PermitDetailOut>) => {
    const restore = holdFocus();
    setBusy(name);
    try {
      const updated = await send();
      showToast(done, 'ok');
      onUpdated?.(updated);
      restore();
    } catch (err) {
      // api() rejects with an Error.
      showToast((err as Error).message, 'error');
    } finally {
      setBusy('');
    }
  };

  return (
    <div className="stack gap-above" role="group" aria-label="Contractor registration">
      {data?.matches.map((match) => (
        <div key={match.id} className="cluster">
          <span>
            {match.same_license ? 'Same license' : 'Same name'}: {match.business_name} ({match.license_number}), {inWords('contractor_status', match.status)}
          </span>
          <BusyButton
            type="button" className="btn sm" busy={busy === `link-${match.id}`} aria-label={`Link ${match.business_name} (${match.license_number})`}
            onClick={() => void change(`link-${match.id}`, 'Contractor linked', () => (
              api<PermitDetailOut>(address, { method: 'PATCH', body: JSON.stringify({ contractor_id: match.id }), opened: permit })
            ))}
          >
            Link
          </BusyButton>
        </div>
      ))}
      {inviting ? <InvitationForm permitId={permit.id} onClose={closeInvitation} /> : (
        <div className="actions">
          {data?.can_register && named && !data.matches.some((match) => match.same_license) && (
            <BusyButton
              type="button" className="btn sm" busy={busy === 'register'}
              onClick={() => void change('register', 'Registration started. Review it under Contractors & Licenses.', () => (
                api<PermitDetailOut>(`${address}/register-contractor`, { method: 'POST' })
              ))}
            >
              Register This Contractor
            </BusyButton>
          )}
          <button type="button" className="btn sm" onClick={() => setInviting(true)}>Email an Invitation</button>
        </div>
      )}
    </div>
  );
}
