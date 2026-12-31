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

import React, { useEffect, useRef, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import { listOf, refresh } from '../../core/loaded.js';
import { usePublicApi } from '../../core/usePublicApi.js';
import LoadError from '../../core/LoadError.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { hasPayableFee } from '../../core/money.js';
import { startCheckout } from '../../public/startCheckout.js';
import { useSetQuery } from '../../core/address.js';
import ProgramSectionHeading from './public/ProgramSectionHeading.jsx';
import ProgramCard from './public/ProgramCard.jsx';
import ProgramRegistrationForm from './public/ProgramRegistrationForm.jsx';
import ProgramStatusLookup from './public/ProgramStatusLookup.jsx';
import RegistrationMessage from './public/RegistrationMessage.jsx';
import { confirmedNotice, pendingConfirmation, registeredNotice } from './public/programRegistrationText.js';
import { useStatusLookup } from '../../core/useStatusLookup.js';
import { useProgramRegistration } from './public/useProgramRegistration.js';
import type { Me } from './public/useReservationForm.js';
import type { PlaceNotice } from './public/RegistrationMessage.jsx';
import type { Program, PublicRegistration } from './types.js';
import type { ProgramRegistrationOut, PublicProgramOut, RegistrationLookupOut } from '../../core/apiTypes/index.js';

/** With a programId, the page of that one program: its form is open and no others are listed. */
export default function ProgramsPublicSection({ me = null, stripeEnabled = false, programId = null }: {
  me?: Me;
  stripeEnabled?: boolean;
  programId?: number | null;
}) {
  const single = programId !== null;
  const setQuery = useSetQuery();
  const { data, error: loadError, reload } = usePublicApi<PublicProgramOut[]>('/api/calendar/programs/public');
  const programs = listOf(data);
  const [selectedProg, setSelectedProg] = useState<Program | null>(null);
  /** What went wrong with confirming or paying, which the form does not show. */
  const [problem, setProblem] = useState('');
  const [place, setPlace] = useState<PlaceNotice | null>(null);
  const [paying, setPaying] = useState(false);

  const [toConfirm, setToConfirm] = useState(pendingConfirmation);
  const [confirming, setConfirming] = useState(false);

  const lookup = useStatusLookup<RegistrationLookupOut>('/api/calendar/programs/registrations/public-lookup', 'registration_number');

  const form = useProgramRegistration({
    me,
    program: selectedProg,
    onSending: () => {
      setProblem('');
      setPlace(null);
    },
    onRegistered: (d, email) => {
      setPlace(registeredNotice(d, email));
      lookup.setNumber(d.registration_number || '');
      setSelectedProg(null);
      return refresh('/api/calendar/programs');
    },
  });

  const openedRef = useRef(false);
  // Somebody who came to confirm a place has registered, so no form opens for them.
  const cameToConfirm = useRef(Boolean(toConfirm));
  useEffect(() => {
    if (!single || openedRef.current || !programs.length) return;
    openedRef.current = true;
    const only = programs.find((p) => p.id === programId);
    if (only?.status === 'open' && !cameToConfirm.current) setSelectedProg(only);
  }, [single, programId, programs]);

  const shown = single ? programs.filter((p) => p.id === programId) : programs;

  if (!single && !programs.length && !loadError && !toConfirm && !place && !problem) return null;

  function openForm(p: Program) {
    setSelectedProg(p);
    form.setError(null);
    setProblem('');
    setPlace(null);
    requestAnimationFrame(() => document.getElementById('prog-reg-form-heading')?.focus?.());
  }

  async function confirmSpot() {
    setConfirming(true);
    setProblem('');
    try {
      const d = await publicFetch<ProgramRegistrationOut>(`/api/calendar/programs/${toConfirm!.programId}/register`, {
        body: { confirm_token: toConfirm!.token },
        fallback: 'Your spot could not be confirmed',
      });
      setPlace(confirmedNotice(d));
      lookup.setNumber(d.registration_number);
      setToConfirm(null);
      setQuery({ confirm_registration: '', program: '' });
    } catch (err) {
      setProblem((err as Error).message || 'Your spot could not be confirmed');
    } finally {
      setConfirming(false);
    }
  }

  async function startPayment(reg: PublicRegistration) {
    setPaying(true);
    setProblem('');
    try {
      await startCheckout('program_registration', reg.id, reg.registration_number);
    } catch (err) {
      setProblem((err as Error).message || 'Payment failed');
      setPaying(false);
    }
  }

  const canPay = (reg: PublicRegistration) => Boolean(stripeEnabled && reg.id && reg.status === 'confirmed'
    && reg.payment_status === 'unpaid' && hasPayableFee(reg.fee_amount));

  return (
    <div className="card gap-above">
      <ProgramSectionHeading single={single} />

      {toConfirm && (
        <div className="gap-below">
          <p className="gap-below-sm flush-top">Confirm your program registration to keep your spot.</p>
          <BusyButton className="btn primary" busy={confirming} onClick={confirmSpot}>
            {confirming ? 'Confirming…' : 'Confirm My Spot'}
          </BusyButton>
        </div>
      )}

      {problem && <div role="alert" className="error-msg">{problem}</div>}
      {place && (
        <RegistrationMessage
          key={place.registration.registration_number}
          place={place}
          showPay={canPay(place.registration)}
          paying={paying}
          startPayment={startPayment}
        />
      )}

      {loadError && (
        <LoadError what="Programs" message={loadError} onRetry={reload} />
      )}

      <div className="list-grid">
        {shown.map((p) => (
          <ProgramCard key={p.id} program={p} single={single} formOpen={Boolean(selectedProg)} onRegister={openForm} />
        ))}
      </div>

      {selectedProg && (
        <ProgramRegistrationForm
          program={selectedProg}
          single={single}
          form={form}
          onCancel={() => setSelectedProg(null)}
        />
      )}

      <ProgramStatusLookup lookup={lookup} canPay={canPay} paying={paying} startPayment={startPayment} />
    </div>
  );
}
