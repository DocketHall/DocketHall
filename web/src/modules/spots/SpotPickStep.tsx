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
import SpotPicker from './SpotPicker.jsx';
import { formatCents } from '../../core/money.js';
import SpotWaitlist from './SpotWaitlist.jsx';
import { wallTime } from './saleDates.js';
import ResidentsOnlyNote from './ResidentsOnlyNote.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import FormError from '../../core/FormError.jsx';
import { isResident } from '../../core/savedAddresses.js';
import type { loadKnownContact } from '../../core/contactPrefill.js';
import type { HoldAppForm } from './useSpotForms.js';
import type { Dispatch, Ref, SetStateAction } from 'react';
import type { SavedAddress } from '../../core/savedAddresses.js';
import type { PickedSpot, PublicSpot, PublicSpotMap, PublicSpotPeriod } from './types.js';
import { CONTACT_NEEDED, EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import { useUploadKind } from '../../core/uploadKinds.js';

/** Who the spots are held for. */
function HoldForm({ period, form }: { period: PublicSpotPeriod; form: HoldAppForm }) {
  const emailNeeded = Boolean(period.email_required);
  return (
    <Form of={form} className="form-stack" aria-label="Hold your spots">
      <Field label="Your name" required>
        <input maxLength={200} autoComplete="name" {...form.register('name')} />
      </Field>
      <div className="field-row">
        <Field label="Email" required={emailNeeded} hint={emailNeeded ? 'If you pay later, we email you a link that keeps your spots.' : `${CONTACT_NEEDED}.`}>
          <input type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('email')} />
        </Field>
        <Field label="Phone" hint={emailNeeded ? undefined : 'With only a phone number, we cannot email you a confirmation.'}>
          <input type="tel" maxLength={PHONE_LENGTH} autoComplete="tel" {...form.register('phone')} />
        </Field>
      </div>
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>Continue and hold for {period.hold_minutes} minutes</BusyButton>
      </div>
    </Form>
  );
}

/** Choosing spots on the map, then holding them. */
export default function SpotPickStep({
  me, stripeEnabled, headingRef, periods, period, mapId, layout, layoutError, loadLayout, picked, setPicked, setMapId, setPeriodId,
  form,
}: {
  me?: (NonNullable<Parameters<typeof loadKnownContact>[0]> & { addresses?: SavedAddress[] }) | null;
  stripeEnabled: boolean;
  headingRef: Ref<HTMLHeadingElement>;
  periods: PublicSpotPeriod[];
  period: PublicSpotPeriod;
  mapId: string;
  layout: PublicSpotMap | null;
  layoutError: string;
  loadLayout: () => void;
  picked: Map<number, PickedSpot>;
  setPicked: Dispatch<SetStateAction<Map<number, PickedSpot>>>;
  setMapId: (id: string) => void;
  setPeriodId: (id: string) => void;
  form: HoldAppForm;
}) {
  const canPay = Boolean(period?.on_sale && (stripeEnabled || period.pay_later_days > 0));
  const canBuy = canPay && (!period.residents_only || isResident(me));
  const total = [...picked.values()].reduce((sum, s) => sum + s.price_cents, 0);

  function toggle(spot: PublicSpot) {
    setPicked((prev) => {
      const next = new Map(prev);
      if (next.has(spot.id)) next.delete(spot.id);
      else next.set(spot.id, { ...spot, mapName: layout!.name }); // a spot can only be picked from a layout on screen
      return next;
    });
  }

  const file = useUploadKind('spot_application');
  return (
    <>
      <h3 ref={headingRef}>Choose your spots</h3>
      {period.residents_only && <ResidentsOnlyNote me={me} limit={period.household_limit} />}
      {period.renewals_open && (
        <p>
          <strong>Spots from last season are kept for the people who had them until {wallTime(period.renewals_until)}.</strong>{' '}
          If one was yours, {me ? 'it is marked "yours" when your account has the email address you reserved it with' : <><a href={`/?next=${encodeURIComponent(window.location.pathname)}`}>sign in</a> with the email address you reserved it with</>}.
        </p>
      )}
      {period.attachment_required && (
        <p>
          <strong>Have this ready before you hold a spot:</strong> {period.attachment_label || 'a required document'}{' '}
          ({file ? `${file.types}, ${file.size}` : 'a file'}). You add it while the spot is held, and cannot finish without it.
        </p>
      )}
      <SpotWaitlist key={mapId} me={me ?? null} mapId={mapId} />
      <SpotPicker
        periods={periods} period={period} mapId={mapId} layout={layout} layoutError={layoutError} onRetry={loadLayout}
        picked={picked} canBuy={canBuy} canPay={canPay} onToggle={toggle} onMap={setMapId}
        onPeriod={(id) => {
          setPeriodId(id);
          setMapId(String(periods.find((p) => String(p.id) === id)!.maps[0].id)); // the id is one of the options
          setPicked(new Map());
        }}
      />
      {canBuy && (
        <p role="status">
          {picked.size
            ? `Selected: ${[...picked.values()].map((s) => `${s.mapName} ${s.label}`).join(', ')} · ${formatCents(total)}`
            : 'No spots selected yet.'}
        </p>
      )}
      {picked.size === 0 && <FormError error={form.error} />}
      {picked.size > 0 && (
        <HoldForm period={period} form={form} />
      )}
    </>
  );
}
