/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useCallback, useEffect, useState } from 'react';
import { anyOf, useModuleRentals } from './moduleRentals.js';
import { publicJson } from '../../public/publicJson.js';
import { useCheckoutReturn } from '../../public/useCheckoutReturn.js';
import ReserveIndex from './ReserveIndex.jsx';
import ReserveItem from './ReserveItem.jsx';

const PAGE_TITLE = 'Reservations & Rentals';

/** One kind of thing the city rents: its list, or null while loading or when it is switched off. */
function useOffered(on, url, pick) {
  const [state, setState] = useState({ list: null, error: '' });
  const load = useCallback(() => {
    if (!on) return;
    setState({ list: null, error: '' });
    publicJson(url)
      .then((d) => setState({ list: pick(d) || [], error: '' }))
      .catch((err) => setState({ list: null, error: err.message }));
  }, [on, url, pick]);
  useEffect(() => { load(); }, [load]);
  return { on, ...state, load, loading: on && !state.list && !state.error };
}

const pickFacilities = (d) => d?.facilities;
const pickPrograms = (d) => (Array.isArray(d) ? d : []);

/** What the address names, and the list it should be in. */
function findRental(slug, facilities, programs, rentals) {
  const match = /^(facility|program)-(\d+)(?:-|$)/.exec(slug);
  const kind = !slug ? '' : match ? match[1] : 'module';
  const id = match ? Number(match[2]) : null;
  const source = { facility: facilities, program: programs, module: anyOf(rentals) }[kind];

  const facility = kind === 'facility' ? facilities.list?.find((f) => f.id === id) : null;
  const program = kind === 'program' ? programs.list?.find((p) => p.id === id) : null;
  const rental = kind === 'module' ? rentals.find((r) => r.list?.some((i) => i.slug === slug)) : null;
  const rented = rental?.list.find((i) => i.slug === slug);
  const item = facility || program || rented;
  // Switched off counts as not offered; a failed load does not.
  const missing = Boolean(slug) && !item && (!source.on || Boolean(source.list));
  return { kind, id, source, facility, program, rental, rented, item, missing };
}

export default function ReservePublicTab({ me = null, features = /** @type {Record<string, boolean>} */ ({}), modules = /** @type {string[]} */ ([]), slug = '', onSelect, onTitle }) {
  const { paymentsEnabled, paymentChecks, payMsg } = useCheckoutReturn();
  const facilities = useOffered(features.reservations !== false, '/api/calendar/facilities/public', pickFacilities);
  const rentals = useModuleRentals(modules);
  const programs = useOffered(features.programs !== false, '/api/calendar/programs/public', pickPrograms);

  const found = findRental(slug, facilities, programs, rentals);
  const { item, missing } = found;
  const title = item ? (item.title || item.name) : missing ? 'Not available' : '';

  useEffect(() => { onTitle?.(title); }, [title, onTitle]);

  const banner = payMsg.text && (
    <div className={`${payMsg.isError ? 'error-msg' : 'ok-msg'} flush`} role={payMsg.isError ? 'alert' : 'status'}>
      {payMsg.text}
    </div>
  );
  /** @type {import('react').CSSProperties} */
  const column = { display: 'flex', flexDirection: 'column', gap: '1rem' };

  return (
    <div style={column}>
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
