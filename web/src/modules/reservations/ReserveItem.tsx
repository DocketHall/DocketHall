/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import CalendarPublicTab from '../calendar/CalendarPublicTab.jsx';
import ProgramsPublicSection from '../calendar/ProgramsPublicSection.jsx';
import { facilityPrice } from './reservePrices.js';
import LoadFailed from './LoadFailed.jsx';
import { shownFee } from '../../core/money.js';
import type { ReactNode } from 'react';
import type { LoadedRentalSource, Offered, RentalCard, RentedFacility, RentedProgram, Visitor } from './types.js';

function ItemHeader({ name, description, price }: { name: string; description?: string; price?: string }) {
  return (
    <div>
      <h1 className="flush-top gap-below-sm">{name}</h1>
      {description && <p className="gap-below-sm flush-top wrap-anywhere keep-lines">{description}</p>}
      {price && <p className="strong flush-top flush-bottom">{price}</p>}
    </div>
  );
}

/** The page of one facility, program or rented thing. */
export default function ReserveItem({
  me, features, slug, onSelect, banner, source, item, missing, kind, id, pageTitle, facility, program, rented, rental,
  paymentsEnabled, paymentChecks,
}: {
  me?: Visitor;
  features: Record<string, boolean>;
  slug: string;
  onSelect: (slug: string) => void;
  banner: ReactNode;
  source: Offered<unknown>;
  item: unknown;
  missing: boolean;
  kind: string;
  id: number | null;
  pageTitle: string;
  facility?: RentedFacility | null;
  program?: RentedProgram | null;
  rented?: RentalCard;
  rental?: LoadedRentalSource | null;
  paymentsEnabled: boolean;
  paymentChecks: number;
}) {
  const indexLink = (label: string) => (
    <a href="/reserve" onClick={(e) => { e.preventDefault(); onSelect(''); }}>{label}</a>
  );
  return (
    <>
      <p className="flush">{indexLink('All reservations & rentals')}</p>
      {banner}
      {source.loading && !item && <LoadingSkeleton variant="table" label="Loading…" />}
      {!item && <LoadFailed what={pageTitle} source={source} />}
      {missing && (
        <div className="card">
          <h1>Not available</h1>
          <p className="flush">
            There is nothing to reserve at this address, or it is no longer offered. {indexLink('See what the city rents')}.
          </p>
        </div>
      )}

      {facility && <ItemHeader name={facility.name} description={facility.description} price={facilityPrice(facility)} />}
      {/* An address that is no longer offered still looks up reservations already made. */}
      {kind === 'facility' && source.on && (facility || missing) && (
        <CalendarPublicTab key={slug} me={me} features={features} mode="facility" facilityId={facility?.id ?? null} />
      )}

      {program && <ItemHeader name={program.title} description={program.description} price={shownFee(program.fee_amount)} />}
      {kind === 'program' && source.on && (program || missing) && (
        <ProgramsPublicSection key={id} me={me} stripeEnabled={paymentsEnabled} programId={id} />
      )}

      {rented && rental && (
        <>
          <ItemHeader name={rented.name} description={rented.description} price={rented.price} />
          <rental.Page key={slug} me={me} slug={slug} stripeEnabled={paymentsEnabled} paymentChecks={paymentChecks} />
        </>
      )}
    </>
  );
}
