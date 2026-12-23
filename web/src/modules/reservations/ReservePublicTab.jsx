/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useCallback, useEffect, useState } from 'react';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { formatDateOnly } from '../../core/api.js';
import { facilitySlug, programSlug, reservePath } from '../../core/reservePaths.js';
import CalendarPublicTab from '../calendar/CalendarPublicTab.jsx';
import ProgramsPublicSection from '../calendar/ProgramsPublicSection.jsx';
import { anyOf, useModuleRentals } from './moduleRentals.js';
import { publicJson } from '../../public/publicJson.js';
import { useCheckoutReturn } from '../../public/useCheckoutReturn.js';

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

const facilityPrice = (f) => [
  `${f.daily_fee || 'Free'} per day`,
  f.hourly_fee ? `${f.hourly_fee} per hour` : '',
  f.deposit_amount ? `${f.deposit_amount} deposit` : '',
].filter(Boolean).join(' · ');
const programPrice = (p) => [p.fee_amount, p.start_date ? `Starts ${formatDateOnly(p.start_date)}` : ''].filter(Boolean).join(' · ');

function LoadFailed({ what, source }) {
  if (!source.error) return null;
  return (
    <div role="alert" className="error-msg">
      {what} could not be loaded: {source.error}{' '}
      <button type="button" className="btn sm" onClick={source.load}>Try Again</button>
    </div>
  );
}

function CardGroup({ heading, cards, onSelect }) {
  if (!cards.length) return null;
  return (
    <section aria-label={heading}>
      <h2 style={{ fontSize: '1.15rem', margin: '0 0 .6rem' }}>{heading}</h2>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 290px), 1fr))', gap: '1rem' }}>
        {cards.map((c) => (
          <div key={c.slug} className="card" style={{ marginBottom: 0 }}>
            <h3 style={{ margin: '0 0 .35rem', fontSize: '1.05rem' }}>
              <a href={reservePath(c.slug)} onClick={(e) => { e.preventDefault(); onSelect(c.slug); }}>{c.name}</a>
            </h3>
            {c.description && <p className="muted" style={{ margin: '0 0 .35rem' }}>{c.description}</p>}
            <p style={{ margin: 0, fontWeight: 600 }}>{c.price}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function ItemHeader({ name, description, price }) {
  return (
    <div>
      <h1 style={{ margin: '0 0 .35rem', fontSize: '1.75rem' }}>{name}</h1>
      {description && <p style={{ margin: '0 0 .35rem', whiteSpace: 'pre-wrap' }}>{description}</p>}
      {price && <p style={{ margin: 0, fontWeight: 600 }}>{price}</p>}
    </div>
  );
}

export default function ReservePublicTab({ me = null, features = /** @type {Record<string, boolean>} */ ({}), modules = /** @type {string[]} */ ([]), slug = '', onSelect, onTitle }) {
  const { paymentsEnabled, paymentChecks, payMsg } = useCheckoutReturn();
  const facilities = useOffered(features.reservations !== false, '/api/calendar/facilities/public', pickFacilities);
  const rentals = useModuleRentals(modules);
  const programs = useOffered(features.programs !== false, '/api/calendar/programs/public', pickPrograms);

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
  const title = item ? (item.title || item.name) : missing ? 'Not available' : '';

  useEffect(() => { onTitle?.(title); }, [title, onTitle]);

  const banner = payMsg.text && (
    <div className={payMsg.isError ? 'error-msg' : 'ok-msg'} role={payMsg.isError ? 'alert' : 'status'} style={{ margin: 0 }}>
      {payMsg.text}
    </div>
  );
  const indexLink = (label) => (
    <a href="/reserve" onClick={(e) => { e.preventDefault(); onSelect(''); }}>{label}</a>
  );
  /** @type {import('react').CSSProperties} */
  const column = { display: 'flex', flexDirection: 'column', gap: '1rem' };

  if (!slug) {
    const facilityCards = (facilities.list || []).map((f) => ({ slug: facilitySlug(f), name: f.name, description: f.description, price: facilityPrice(f) }));
    const programCards = (programs.list || []).map((p) => ({ slug: programSlug(p), name: p.title, description: p.description, price: programPrice(p) }));
    const loading = facilities.loading || programs.loading || rentals.some((r) => r.loading);
    const failed = facilities.error || programs.error || rentals.some((r) => r.error);
    return (
      <div style={column}>
        {banner}
        {loading && <LoadingSkeleton variant="table" label="Loading reservations…" />}
        <LoadFailed what="Facilities" source={facilities} />
        {rentals.map((r) => <LoadFailed key={r.id} what={r.heading} source={r} />)}
        <LoadFailed what="Programs" source={programs} />
        <CardGroup heading="Facilities" cards={facilityCards} onSelect={onSelect} />
        {rentals.map((r) => <CardGroup key={r.id} heading={r.heading} cards={r.list || []} onSelect={onSelect} />)}
        <CardGroup heading="Programs" cards={programCards} onSelect={onSelect} />
        {!loading && !failed && !facilityCards.length && !programCards.length && !rentals.some((r) => r.list?.length) && (
          <div className="card">
            <p className="muted" style={{ margin: 0 }}>There is nothing to reserve online right now.</p>
          </div>
        )}
      </div>
    );
  }

  return (
    <div style={column}>
      <p style={{ margin: 0 }}>{indexLink('All reservations & rentals')}</p>
      {banner}
      {source.loading && !item && <LoadingSkeleton variant="table" label="Loading…" />}
      {!item && <LoadFailed what={PAGE_TITLE} source={source} />}
      {missing && (
        <div className="card">
          <h1 style={{ marginTop: 0 }}>Not available</h1>
          <p style={{ marginBottom: 0 }}>
            There is nothing to reserve at this address, or it is no longer offered. {indexLink('See what the city rents')}.
          </p>
        </div>
      )}

      {facility && <ItemHeader name={facility.name} description={facility.description} price={facilityPrice(facility)} />}
      {/* An address that is no longer offered still looks up reservations already made. */}
      {kind === 'facility' && source.on && (facility || missing) && (
        <CalendarPublicTab key={slug} me={me} features={features} mode="facility" facilityId={facility?.id ?? null} />
      )}

      {program && <ItemHeader name={program.title} description={program.description} price={program.fee_amount} />}
      {kind === 'program' && source.on && (program || missing) && (
        <ProgramsPublicSection key={id} me={me} stripeEnabled={paymentsEnabled} programId={id} />
      )}

      {rented && (
        <>
          <ItemHeader name={rented.name} description={rented.description} price={rented.price} />
          <rental.Page key={slug} me={me} slug={slug} stripeEnabled={paymentsEnabled} paymentChecks={paymentChecks} />
        </>
      )}
    </div>
  );
}
