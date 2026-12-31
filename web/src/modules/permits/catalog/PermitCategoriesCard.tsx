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

import { useState } from 'react';
import NewCategoryForm from './NewCategoryForm.jsx';
import PermitCategoryCard from './PermitCategoryCard.jsx';
import { useToast } from '../../../core/toast.jsx';
import type { ExpandSignal } from './usePermitCategory.js';
import type { PermitType, PermitUse } from '../detailTypes.js';

export default function PermitCategoriesCard({ types, uses }: { types: PermitType[]; uses: PermitUse[] }) {
  const [expandSignal, setExpandSignal] = useState<ExpandSignal | null>(null);
  const showToast = useToast();
  return (
    <div className="card">
      <div className="between card-heading">
        <h2>Permit Categories &amp; Items</h2>
        <div className="actions">
          <button type="button" className="btn sm" onClick={() => setExpandSignal({ open: true, v: Date.now() })}>
            Expand All
          </button>
          <button type="button" className="btn sm" onClick={() => setExpandSignal({ open: false, v: Date.now() })}>
            Collapse All
          </button>
        </div>
      </div>
      <p className="muted card-intro">
        Each <strong>Permit Category</strong> (e.g., Building Permit, Variance Application) defines the form fields and renewal rules.
        Inside each category, add specific <strong>Permit Items</strong> (e.g., Deck, New Home) with their fee and required attachments (COI, Plans, Survey).
      </p>

      <NewCategoryForm sortOrder={types.length + 1} />

      {types.map((t) => (
        <PermitCategoryCard
          key={t.id}
          permitType={t}
          uses={uses.filter(u => u.permit_type_id === t.id)}
          showToast={showToast}
          expandSignal={expandSignal}
        />
      ))}
    </div>
  );
}
