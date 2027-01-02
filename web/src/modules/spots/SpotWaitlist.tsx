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

import React, { useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import { api } from '../../core/api.js';
import { loadKnownContact } from '../../core/contactPrefill.js';
import { PHONE_LENGTH } from '../../core/contactLimits.js';
import { useAppForm } from '../../core/form.js';
import { formatDateOnly } from '../../core/format.js';
import { refresh } from '../../core/loaded.js';
import { usePublicApi } from '../../core/usePublicApi.js';
import { counted } from '../../core/words.js';
import { wallTime } from './saleDates.js';
import type { PublicWaitlistOut } from '../../core/apiTypes/index.js';

const ACCOUNT = '/app/my-account';
type Me = Parameters<typeof loadKnownContact>[0];

function JoinForm({ me, url }: { me: Me; url: string }) {
  const [known] = useState(() => {
    const { name, phone } = loadKnownContact(me);
    return { name, phone, note: '' };
  });
  const form = useAppForm({
    values: known,
    send: (body) => api<PublicWaitlistOut>(url, { method: 'POST', body }),
    done: () => refresh('/api/calendar/spots/public'),
  });
  return (
    <Form of={form} className="form-stack" aria-label="Join the waiting list">
      <div className="field-row">
        <Field label="Name for the waiting list" required>
          <input maxLength={200} autoComplete="name" {...form.register('name')} />
        </Field>
        <Field label="Phone for the waiting list">
          <input type="tel" maxLength={PHONE_LENGTH} autoComplete="tel" {...form.register('phone')} />
        </Field>
      </div>
      <Field label="What you need, such as the size of your boat">
        <input maxLength={500} {...form.register('note')} />
      </Field>
      <div className="form-actions"><BusyButton type="submit" className="btn" busy={form.busy}>Join the waiting list</BusyButton></div>
    </Form>
  );
}

const FIRST = {
  sign_in: () => <p><a href={`/?next=${encodeURIComponent(window.location.pathname)}`}>Sign in or create an account</a> to join it.</p>,
  confirm_email: () => <p>To join it, first confirm your email address under <a href={ACCOUNT}>My Account</a>.</p>,
  verify_address: () => <p>It is for residents. To join it, ask the city to verify your address under <a href={ACCOUNT}>My Account</a>.</p>,
  spots_free: () => <p>Reserve an open spot below. You can join the list once they are all taken.</p>,
  no: () => <p>To join it, contact city hall.</p>,
};

/** The waiting list of the place on screen: how long it is, and one's own place. Nothing when it has none. */
export default function SpotWaitlist({ me, mapId }: { me: Me; mapId: string }) {
  const url = `/api/calendar/spots/public/maps/${mapId}/waitlist`;
  const { data, error, reload } = usePublicApi<PublicWaitlistOut>(mapId ? url : null, { fallback: 'The waiting list could not be loaded.' });
  const [busy, setBusy] = useState(false);
  const [leaveError, setLeaveError] = useState<unknown>(null);
  if (error) return <LoadError message={error} onRetry={reload} />;
  if (!data?.waitlist) return null;
  const { mine, waiting, may_join: mayJoin } = data;

  async function leave() {
    setBusy(true);
    setLeaveError(null);
    try {
      await api<PublicWaitlistOut>(url, { method: 'DELETE' });
      await refresh('/api/calendar/spots/public');
    } catch (err) {
      setLeaveError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="spot-waitlist-title">
      <h3 id="spot-waitlist-title">Waiting list</h3>
      <p>
        {waiting ? `${counted(waiting, 'person is', 'people are')} waiting for a spot here. Free spots are offered to them.` : 'Nobody is waiting.'}
      </p>
      {mine ? (
        <>
          <p role="status"><strong>You are number {mine.place}.</strong> You have been waiting since {formatDateOnly(mine.joined_on)}.</p>
          {mine.offered_until && (
            <p><strong>Spot {mine.offered_spot} is kept for you for {mine.offered_period} until {wallTime(mine.offered_until)}.</strong> Select it below to reserve it.</p>
          )}
          <FormError error={leaveError} />
          <p><BusyButton className="btn sm" busy={busy} onClick={leave}>Leave the list</BusyButton></p>
        </>
      ) : mayJoin === 'yes' ? <JoinForm me={me} url={url} /> : FIRST[mayJoin]()}
    </section>
  );
}
