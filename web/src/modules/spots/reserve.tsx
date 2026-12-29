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
import { formatCents } from '../../core/money.js';
import { periodToShow } from './periodToShow.js';
import SpotsPublicSection from './SpotsPublicSection.jsx';
import type { ComponentProps } from 'react';
import type { PublicSpotPeriod } from './types.js';

type SectionProps = ComponentProps<typeof SpotsPublicSection>;

/** Periods that share a link name are one page; it shows the one on sale, else the next. */
function pages(periods: PublicSpotPeriod[]) {
  const byLink = new Map<string, PublicSpotPeriod[]>();
  for (const p of periods) byLink.set(p.link_name, [...(byLink.get(p.link_name) || []), p]);
  return [...byLink].map(([slug, list]) => ({ slug, current: periodToShow(list)! })); // every list has a period
}

function SpotRental({ me, slug, stripeEnabled, paymentChecks }: {
  me?: SectionProps['me']; slug: string; stripeEnabled?: boolean; paymentChecks?: number;
}) {
  return <SpotsPublicSection me={me} stripeEnabled={stripeEnabled} paymentChecks={paymentChecks} linkName={slug} />;
}

/** What this module adds to Reservations & Rentals. See modules/reservations/moduleRentals.js. */
const spotRentals = {
  heading: 'Spot rentals',
  url: '/api/calendar/spots/public',
  items: (answer?: { periods?: PublicSpotPeriod[] }) => pages(answer?.periods || []).map(({ slug, current }) => ({
    slug,
    name: current.name,
    description: current.maps
      .filter((m) => m.description)
      .map((m) => (current.maps.length > 1 ? `${m.name}: ${m.description}` : m.description))
      .join('\n'),
    price: `${formatCents(current.price_cents)} per spot`,
  })),
  Page: SpotRental,
};

export default spotRentals;
