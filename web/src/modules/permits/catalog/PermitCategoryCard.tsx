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
import type { CustomField } from '../detailTypes.js';
import type { PermitCategoryProps } from './usePermitCategory.js';

const saveQuestions = (url: string) => async (next: CustomField[], was: CustomField[]) => {
  await api(url, { method: 'PATCH', body: JSON.stringify({ custom_fields: next }), opened: { custom_fields: was } });
  await refresh('/api/permits');
};

export default function PermitCategoryCard(props: PermitCategoryProps) {
  const { permitType, uses, showToast } = props;
  const { expanded, toggle, editingCategory, editCategory, closeCategory, editingUseId, editUse, closeUse } = usePermitCategory(props);
  const editedItem = uses.find((use) => use.id === editingUseId);
  return (
    <div className="panel box-pad gap-below">
      <CategoryHeader
        permitType={permitType} uses={uses} showToast={showToast}
        expanded={expanded} onToggle={toggle} editing={editingCategory} onEdit={editCategory} onClose={closeCategory}
      />

      {expanded && editingCategory && (
        <div className="subpanel">
          <CategoryEditForm permitType={permitType} showToast={showToast} onClose={closeCategory} />

          {/* These save on their own, so they stay outside the category form. */}
          <CustomFieldsEditor
            title="Custom Form Questions"
            questions={permitType.custom_fields}
            onSave={saveQuestions(`/api/permits/admin/types/${permitType.id}`)}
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
          <PermitItemsTable permitType={permitType} uses={uses} showToast={showToast} editingId={editingUseId} onEdit={editUse} onClose={closeUse} />
          {/* Saved on their own too, so they stay below the row being edited. */}
          {editedItem && (
            <div className="subpanel" role="group" aria-label={`Questions for ${editedItem.name}`}>
              <p>Asked only on an application for <strong>{editedItem.name}</strong>, after the questions of the category.</p>
              <CustomFieldsEditor
                key={editedItem.id}
                title="Questions for This Item"
                questions={editedItem.custom_fields}
                onSave={saveQuestions(`/api/permits/admin/uses/${editedItem.id}`)}
              />
            </div>
          )}
          <NewPermitItemForm permitTypeId={permitType.id} sortOrder={uses.length + 1} />
        </>
      )}
    </div>
  );
}
