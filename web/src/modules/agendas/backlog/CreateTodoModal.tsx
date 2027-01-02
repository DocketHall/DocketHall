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
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { refresh } from '../../../core/loaded.js';
import { useToast } from '../../../core/toast.jsx';
import TodoFields from './TodoFields.jsx';
import { EMPTY_TODO, todoField, useTodoForm } from './useTodoForm.js';
import type { TodoContext } from '../types.js';

interface CreateTodoModalProps {
  context: TodoContext;
  bodies?: string[];
  onClose: () => void;
}

export default function CreateTodoModal({ context, bodies = [], onClose }: CreateTodoModalProps) {
  const showToast = useToast();
  const form = useTodoForm({ ...EMPTY_TODO, title: context.title || '', target_body: context.body || '', seen_by: '' }, {
    source: { source_agenda_id: context.agendaId, source_item_id: context.itemId },
    onSaved: () => {
      showToast('Todo created from agenda item', 'ok');
      void refresh('/api/agendas');
      onClose();
    },
  });
  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="create-todo-dialog-title" onClose={onClose} busy={form.busy}>
      <div className="modal-card sm">
        <ModalHeader id="create-todo-dialog-title">Create Todo from Item</ModalHeader>
        <p className="muted flush-top">
          Create a tracked follow-up todo linked to this agenda item.
        </p>
        <Form of={form}>
          <TodoFields form={form} bodies={bodies}>
            <Field label="Who Sees It" className="gap-below" hint="Council members see the title, the person, the day and whether it is done, beside the decision on this item.">
              <select {...todoField(form, 'seen_by')}>
                <option value="">Staff only</option>
                <option value="council">Staff and council members</option>
              </select>
            </Field>
          </TodoFields>
          <div className="modal-footer">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>Create Todo</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
