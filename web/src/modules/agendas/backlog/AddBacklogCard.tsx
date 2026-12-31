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
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import TodoFields from './TodoFields.jsx';
import { EMPTY_TODO, todoField, type TodoForm } from './useTodoForm.js';

/** What a new item of the backlog starts with. */
export const EMPTY_ITEM = { ...EMPTY_TODO, section: '', presenter: '', folder: '', recommended_motion: '', fiscal_impact: '' };

/** Adds an item to the backlog. The page holds what was typed, so that it is kept while the person looks at the list. */
export default function AddBacklogCard({ form, bodies }: { form: TodoForm; bodies: string[] }) {
  return (
    <div className="card">
      <h2>Add Todo or Backlog Item</h2>
      <Form of={form}>
        <TodoFields form={form} bodies={bodies}>
          <div className="row gap-below">
            <Field label="Suggested Section" className="field-sm">
              <input list="backlog-sections-datalist" placeholder="e.g. New Business" {...todoField(form, 'section')} />
            </Field>
            <Field label="Presenter" className="field-sm">
              <input placeholder="e.g. Public Works" {...todoField(form, 'presenter')} />
            </Field>
            <Field label="Folder (optional)" className="field-sm">
              <input list="backlog-folders-datalist" placeholder="e.g. Capital Projects" {...todoField(form, 'folder')} />
            </Field>
            <Field label="Recommended Motion" className="field-md">
              <input placeholder="e.g. Move to approve..." {...todoField(form, 'recommended_motion')} />
            </Field>
            <Field label="Fiscal Impact" className="field-md">
              <input placeholder="e.g. $12,000 Water Fund" {...todoField(form, 'fiscal_impact')} />
            </Field>
          </div>
        </TodoFields>
        <BusyButton type="submit" className="btn primary" busy={form.busy}>Add to Backlog</BusyButton>
      </Form>
    </div>
  );
}
