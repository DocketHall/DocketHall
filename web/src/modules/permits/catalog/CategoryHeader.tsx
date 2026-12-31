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

import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import CategoryBadges from './CategoryBadges.jsx';
import { openInstead } from '../../../core/useEditAddress.js';
import type { PermitType, PermitUse, ShowToast } from '../detailTypes.js';

interface CategoryHeaderProps {
  permitType: PermitType;
  uses: PermitUse[];
  showToast: ShowToast;
  expanded: boolean;
  onToggle: () => void;
  editing: boolean;
  onEdit: () => void;
  onClose: () => void;
}

export default function CategoryHeader({ permitType, uses, showToast, expanded, onToggle, editing, onEdit, onClose }: CategoryHeaderProps) {
  return (
    <div className={`between${expanded ? ' gap-below' : ''}`}>
      <div
        role="button"
        tabIndex={0}
        aria-expanded={expanded}
        onClick={onToggle}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onToggle(); } }}
        className="field-main clickable"
      >
        <span aria-hidden="true" className="strong gap-right">
          {expanded ? '▾' : '▸'}
        </span>
        <CategoryBadges permitType={permitType} uses={uses} />
        <span className="muted gap-left">
          {(permitType.required_fields || []).length} required · {(permitType.custom_fields || []).length} custom · {(permitType.workflow_template || []).length} steps
        </span>
        {permitType.description && <div className="muted">{permitType.description}</div>}
      </div>
      <div className="actions">
        <button
          type="button"
          className="btn sm"
          aria-expanded={expanded}
          aria-label={`${expanded ? 'Collapse' : 'Expand'} ${permitType.name}`}
          onClick={onToggle}
        >
          {expanded ? 'Collapse' : 'Expand'}
        </button>
        <button
          type="button"
          className="btn sm"
          aria-expanded={editing}
          aria-label={`${editing ? 'Close Editor' : 'Edit Category & Form'} for ${permitType.name}`}
          onClick={() => (editing ? onClose() : openInstead(onEdit))}
        >
          {editing ? 'Close Editor' : 'Edit Category & Form'}
        </button>
        <button
          type="button"
          className="btn sm danger"
          aria-label={`Remove Category ${permitType.name}`}
          onClick={async () => {
            try {
              await api(`/api/permits/admin/types/${permitType.id}`, { method: 'DELETE' });
              await refresh('/api/permits');
            } catch (err) {
              showToast((err as Error).message, 'error');
            }
          }}
        >
          Remove Category
        </button>
      </div>
    </div>
  );
}
