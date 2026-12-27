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
import ResidentsOnlyNote from './ResidentsOnlyNote.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import { isResident } from '../../core/savedAddresses.js';
import type { Dispatch, FormEvent, Ref, SetStateAction } from 'react';
import type { SavedAddress } from '../../core/savedAddresses.js';
import type { PickedSpot, PublicSpot, PublicSpotMap, PublicSpotPeriod, SpotBuyer } from './types.js';
import { CONTACT_NEEDED, EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';
import { useUploadKind } from '../../core/uploadKinds.js';

/** Who the spots are held for. */
function HoldForm({ period, buyer, setBuyer, error, busy, onSubmit }: {
  period: PublicSpotPeriod;
  buyer: SpotBuyer;
  setBuyer: (buyer: SpotBuyer) => void;
  error: unknown;
  busy: boolean;
  onSubmit: (e: FormEvent) => void;
}) {
  const emailNeeded = Boolean(period.email_required);
  return (
    <form className="form-stack" onSubmit={onSubmit} aria-label="Hold your spots">
      <Field label="Your name" required>
        <input name="name" maxLength={200} autoComplete="name" value={buyer.name} onChange={(e) => setBuyer({ ...buyer, name: e.target.value })} />
      </Field>
      <div className="field-row">
        <Field label="Email" required={emailNeeded} hint={emailNeeded ? 'If you pay later, we email you a link that keeps your spots.' : `${CONTACT_NEEDED}.`}>
          <input name="email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" value={buyer.email} onChange={(e) => setBuyer({ ...buyer, email: e.target.value })} />
        </Field>
        <Field label="Phone" hint={emailNeeded ? undefined : 'With only a phone number, we cannot email you a confirmation.'}>
          <input name="phone" type="tel" maxLength={PHONE_LENGTH} autoComplete="tel" value={buyer.phone} onChange={(e) => setBuyer({ ...buyer, phone: e.target.value })} />
        </Field>
      </div>
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={busy}>Continue and hold for {period.hold_minutes} minutes</BusyButton>
      </div>
    </form>
  );
}

/** Choosing spots on the map, then holding them. */
export default function SpotPickStep({
  me, stripeEnabled, headingRef, periods, period, mapId, layout, layoutError, loadLayout, picked, setPicked, setMapId, setPeriodId,
  buyer, setBuyer, error, busy, onHold,
}: {
  me?: { addresses?: SavedAddress[] } | null;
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
  buyer: SpotBuyer;
  setBuyer: (buyer: SpotBuyer) => void;
  error: unknown;
  busy: boolean;
  onHold: (e: FormEvent) => void;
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
      {period.attachment_required && (
        <p>
          <strong>Have this ready before you hold a spot:</strong> {period.attachment_label || 'a required document'}{' '}
          ({file ? `${file.types}, ${file.size}` : 'a file'}). You add it while the spot is held, and cannot finish without it.
        </p>
      )}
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
      {picked.size === 0 && <FormError error={error} />}
      {picked.size > 0 && (
        <HoldForm period={period} buyer={buyer} setBuyer={setBuyer} error={error} busy={busy} onSubmit={onHold} />
      )}
    </>
  );
}
