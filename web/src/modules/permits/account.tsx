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

import ContractorProfileCard from './ContractorProfileCard.jsx';
import { owedCents } from './permitFees.js';
import type { MyAccountPermitOut } from '../../core/apiTypes/index.js';


type AccountPermit = MyAccountPermitOut;

interface AccountData {
  counts: { open_permits?: number; total_permits?: number; upcoming_inspections?: number };
  inspections?: unknown[];
  permits?: AccountPermit[];
}

const permits = {
  order: 10,
  permission: 'permits.submit',
  tiles: ({ counts, inspections = [] }: AccountData) => [
    { label: 'Open Permits', value: counts.open_permits, detail: `${counts.total_permits ?? 0} total`, to: 'my-permits' },
    { label: 'Upcoming Inspections', value: counts.upcoming_inspections, detail: `${inspections.length} total`, to: 'my-permits' },
  ],
  links: ({ permits = [] }: Pick<AccountData, 'permits'>) => [{ label: `My Permits (${permits.length}) →`, to: 'my-permits' }],
  manages: 'permit applications',
  // The server gives a balance only to a permit that can be paid.
  unpaid: ({ permits = [] }: Pick<AccountData, 'permits'>) => permits
    .filter((p) => owedCents(p) > 0)
    .map((p) => ({
      key: `permit-${p.id}`,
      item_type: 'permit',
      item_id: p.id,
      label: `Permit ${p.permit_number}`,
      detail: `${p.permit_type_name}${p.property_address ? ` — ${p.property_address}` : ''}`,
      reference_number: p.permit_number,
      amount_cents: owedCents(p),
      view: { label: 'View Permit', to: `my-permits/${p.id}` },
    })),
};

const contractors = {
  order: 15,
  feature: 'contractors',
  links: () => [{ label: 'Contractor Registration →', to: 'my-account/contractor' }],
  manages: 'contractor credentials',
  page: {
    id: 'contractor',
    title: 'Contractor Registration',
    text: 'Register your business, upload proof of insurance (COI), and keep your municipal license up to date.',
    Page: ContractorProfileCard,
  },
};

/** What this module adds to My Account. See core/myAccount/accountParts.js. */
export default [permits, contractors];
