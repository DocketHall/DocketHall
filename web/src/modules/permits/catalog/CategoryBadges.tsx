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

import { formatMoney } from '../../../core/api.js';
import type { PermitType, PermitUse } from '../detailTypes.js';

export default function CategoryBadges({ permitType, uses }: { permitType: PermitType; uses: PermitUse[] }) {
  return (
    <>
      <strong>{permitType.name}</strong>
      <span className="badge neutral gap-left">
        {uses.length} {uses.length === 1 ? 'item' : 'items'}
      </span>
      <span className="badge gap-left">
        {permitType.kind === 'annual_license' ? 'Annual License' : 'Zoning / Construction'}
      </span>
      {permitType.expiration_rule && permitType.expiration_rule !== 'none' && (
        <span className="badge gap-left">
          {permitType.expiration_rule === 'calendar_year' ? 'Expires Dec 31' : 'Expires +365d'}
        </span>
      )}
      {permitType.pricing_mode && permitType.pricing_mode !== 'quote_required' && (
        <span className="badge ok gap-left">
          {{ fixed_instant: 'Fixed Instant', base_plus_review: 'Base + Review', valuation: 'By Project Value' }[permitType.pricing_mode]}
          {permitType.pricing_mode !== 'valuation' && permitType.base_fee_cents != null ? ` (${formatMoney((permitType.base_fee_cents / 100))})` : ''}
        </span>
      )}
      {permitType.requires_as_built && (
        <span className="badge warn gap-left">
          As-Built Required
        </span>
      )}
    </>
  );
}
