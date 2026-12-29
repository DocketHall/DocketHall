/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { facilitySlug, programSlug, reservePath } from '../../core/reservePaths.js';
import { facilityPrice, programPrice } from './reservePrices.js';
import LoadFailed from './LoadFailed.jsx';
import type { ReactNode } from 'react';
import type { ModuleRentalSource, RentalCard, RentedFacility, RentedProgram, Source } from './types.js';

function CardGroup({ heading, cards, onSelect }: { heading: string; cards: RentalCard[]; onSelect: (slug: string) => void }) {
  if (!cards.length) return null;
  return (
    <section aria-label={heading}>
      <h2 className="panel-title">{heading}</h2>
      <div className="list-grid">
        {cards.map((c) => (
          <div key={c.slug} className="card flush">
            <h3 className="panel-title wrap-anywhere">
              <a href={reservePath(c.slug)} onClick={(e) => { e.preventDefault(); onSelect(c.slug); }}>{c.name}</a>
            </h3>
            {c.description && <p className="muted gap-below-sm flush-top keep-lines">{c.description}</p>}
            <p className="strong flush-top flush-bottom">{c.price}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

/** Everything the city rents, grouped by kind. */
export default function ReserveIndex({ banner, facilities, programs, rentals, onSelect }: {
  banner: ReactNode;
  facilities: Source<RentedFacility>;
  programs: Source<RentedProgram>;
  rentals: ModuleRentalSource[];
  onSelect: (slug: string) => void;
}) {
  const facilityCards = (facilities.list || []).map((f) => ({ slug: facilitySlug(f), name: f.name, description: f.description, price: facilityPrice(f) }));
  const programCards = (programs.list || []).map((p) => ({ slug: programSlug(p), name: p.title, description: p.description, price: programPrice(p) }));
  const loading = facilities.loading || programs.loading || rentals.some((r) => r.loading);
  const failed = facilities.error || programs.error || rentals.some((r) => r.error);
  return (
    <>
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
          <p className="muted flush">There is nothing to reserve online right now.</p>
        </div>
      )}
    </>
  );
}
