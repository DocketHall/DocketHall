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
import CustomFieldsEditor from './CustomFieldsEditor.jsx';
import WorkflowTemplateEditor from './WorkflowTemplateEditor.jsx';
import { usePermitCategory } from './usePermitCategory.js';
import CategoryHeader from './CategoryHeader.jsx';
import CategoryEditForm from './CategoryEditForm.jsx';
import PermitItemsTable from './PermitItemsTable.jsx';
import NewPermitItemForm from './NewPermitItemForm.jsx';
import type { PermitCategoryProps } from './usePermitCategory.js';

export default function PermitCategoryCard(props: PermitCategoryProps) {
  const vm = usePermitCategory(props);
  const { permitType, expanded, editingCat } = vm;
  return (
    <div className="panel box-pad gap-below">
      <CategoryHeader vm={vm} />

      {expanded && editingCat && (
        <div className="subpanel">
        <CategoryEditForm vm={vm} />

          {/* These save on their own, so they stay outside the category form. */}
          <CustomFieldsEditor
            permitType={permitType}
            onSave={async (next, was) => {
              await api(`/api/permits/admin/types/${permitType.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ custom_fields: next }),
                opened: { custom_fields: was },
              });
              await refresh('/api/permits');
            }}
          />
          <WorkflowTemplateEditor
            permitType={permitType}
            onSave={async (next, was) => {
              await api(`/api/permits/admin/types/${permitType.id}`, {
                method: 'PATCH',
                body: JSON.stringify({ workflow_template: next }),
                opened: { workflow_template: was },
              });
              await refresh('/api/permits');
            }}
          />
        </div>
      )}

      {expanded && (
        <>
          <PermitItemsTable vm={vm} />

      <NewPermitItemForm vm={vm} />
        </>
      )}
    </div>
  );
}
