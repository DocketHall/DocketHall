/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useCallback, useEffect, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import { anyOf, useModuleRentals } from './moduleRentals.js';
import { useCheckoutReturn } from '../../public/useCheckoutReturn.js';
import PaymentConfigError from '../../public/PaymentConfigError.jsx';
import ReserveIndex from './ReserveIndex.jsx';
import ReserveItem from './ReserveItem.jsx';
import type { CSSProperties } from 'react';
import type { LoadedRentalSource, ModuleRentalSource, Offered, RentedFacility, RentedProgram, Visitor } from './types.js';

const PAGE_TITLE = 'Reservations & Rentals';

/** One kind of thing the city rents: its list, or null while loading or when it is switched off. */
function useOffered<T, A>(on: boolean, url: string, pick: (answer: A) => T[] | undefined): Offered<T> {
  const [state, setState] = useState<{ list: T[] | null; error: string }>({ list: null, error: '' });
  const load = useCallback(() => {
    if (!on) return;
    setState({ list: null, error: '' });
    publicFetch<A>(url)
      .then((d) => setState({ list: pick(d) || [], error: '' }))
      .catch((err) => setState({ list: null, error: (err as Error).message }));
  }, [on, url, pick]);
  useEffect(() => { load(); }, [load]);
  return { on, ...state, load, loading: on && !state.list && !state.error };
}

const pickFacilities = (d?: { facilities?: RentedFacility[] }) => d?.facilities;
const pickPrograms = (d: RentedProgram[]) => (Array.isArray(d) ? d : []);

/** What the address names, and the list it should be in. */
function findRental(slug: string, facilities: Offered<RentedFacility>, programs: Offered<RentedProgram>, rentals: ModuleRentalSource[]) {
  const match = /^(facility|program)-(\d+)(?:-|$)/.exec(slug);
  const kind = !slug ? '' : match ? match[1] : 'module';
  const id = match ? Number(match[2]) : null;
  // Without a slug there is no kind and no source, and nothing below reads one.
  const source = ({ facility: facilities, program: programs, module: anyOf(rentals) } as Record<string, Offered<unknown>>)[kind];

  const facility = kind === 'facility' ? facilities.list?.find((f) => f.id === id) : null;
  const program = kind === 'program' ? programs.list?.find((p) => p.id === id) : null;
  // A rental that lists the slug has been read, so it has its page.
  const rental = kind === 'module' ? rentals.find((r) => r.list?.some((i) => i.slug === slug)) as LoadedRentalSource | undefined : null;
  const rented = rental?.list!.find((i) => i.slug === slug);
  const item = facility || program || rented;
  // Switched off counts as not offered; a failed load does not.
  const missing = Boolean(slug) && !item && (!source.on || Boolean(source.list));
  return { kind, id, source, facility, program, rental, rented, item, missing };
}

export default function ReservePublicTab({ me = null, features = {}, modules = [], slug = '', onSelect, onTitle }: {
  me?: Visitor;
  features?: Record<string, boolean>;
  modules?: string[];
  slug?: string;
  onSelect: (slug: string) => void;
  onTitle?: (title: string) => void;
}) {
  const { config, paymentsEnabled, paymentChecks, payMsg } = useCheckoutReturn();
  const facilities = useOffered(features.reservations !== false, '/api/calendar/facilities/public', pickFacilities);
  const rentals = useModuleRentals(modules);
  const programs = useOffered(features.programs !== false, '/api/calendar/programs/public', pickPrograms);

  const found = findRental(slug, facilities, programs, rentals);
  const { item, missing } = found;
  // A program has a title; a facility and a rental have a name.
  const title = item ? ((item as { title?: string }).title || (item as { name: string }).name) : missing ? 'Not available' : '';

  useEffect(() => { onTitle?.(title); }, [title, onTitle]);

  const banner = payMsg.text && (
    <div className={`${payMsg.isError ? 'error-msg' : 'ok-msg'} flush`} role={payMsg.isError ? 'alert' : 'status'}>
      {payMsg.text}
    </div>
  );
  const column: CSSProperties = { display: 'flex', flexDirection: 'column', gap: '1rem' };

  return (
    <div style={column}>
      {slug && <PaymentConfigError config={config} />}
      {!slug ? (
        <ReserveIndex banner={banner} facilities={facilities} programs={programs} rentals={rentals} onSelect={onSelect} />
      ) : (
        <ReserveItem
          me={me} features={features} slug={slug} onSelect={onSelect} banner={banner} {...found} pageTitle={PAGE_TITLE}
          paymentsEnabled={paymentsEnabled} paymentChecks={paymentChecks}
        />
      )}
    </div>
  );
}
