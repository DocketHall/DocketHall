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
import Tag from '../../../core/Tag.jsx';
import type { PermitType, PermitUse } from '../detailTypes.js';
import { counted } from '../../../core/words.js';

export default function CategoryBadges({ permitType, uses }: { permitType: PermitType; uses: PermitUse[] }) {
  return (
    <>
      <strong>{permitType.name}</strong>
      <Tag className="gap-left">
        {counted(uses.length, 'item')}
      </Tag>
      <Tag className="gap-left">
        {permitType.kind === 'annual_license' ? 'Annual License' : 'Zoning / Construction'}
      </Tag>
      {permitType.expiration_rule && permitType.expiration_rule !== 'none' && (
        <Tag className="gap-left">
          {permitType.expiration_rule === 'calendar_year' ? 'Expires Dec 31' : 'Expires +365d'}
        </Tag>
      )}
      {permitType.pricing_mode && permitType.pricing_mode !== 'quote_required' && (
        <Tag tone="ok" className="gap-left">
          {{ fixed_instant: 'Fixed Instant', base_plus_review: 'Base + Review', valuation: 'By Project Value' }[permitType.pricing_mode]}
          {permitType.pricing_mode !== 'valuation' && permitType.base_fee_cents != null ? ` (${formatMoney((permitType.base_fee_cents / 100))})` : ''}
        </Tag>
      )}
      {permitType.decision_days && (
        <Tag className="gap-left">
          Decide in {counted(permitType.decision_days, 'Day')}{permitType.decision_days_extended ? ` (${permitType.decision_days_extended} if Extended)` : ''}
        </Tag>
      )}
      {permitType.contractor_registration === 'required' && (
        <Tag tone="warn" className="gap-left">
          Registered Contractor Required
        </Tag>
      )}
      {permitType.requires_as_built && (
        <Tag tone="warn" className="gap-left">
          {permitType.as_built_criteria?.length ? 'As-Built by Criteria' : 'As-Built Required'}
        </Tag>
      )}
    </>
  );
}
