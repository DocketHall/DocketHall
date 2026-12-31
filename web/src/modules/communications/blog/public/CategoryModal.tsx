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
import { api } from '../../../../core/api.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import CloseDialogButton from '../../../../core/CloseDialogButton.jsx';
import Field from '../../../../core/Field.jsx';
import Form from '../../../../core/Form.jsx';
import { useAppForm } from '../../../../core/form.js';
import { refresh } from '../../../../core/loaded.js';
import ModalDialog from '../../../../core/ModalDialog.jsx';
import ModalHeader from '../../../../core/ModalHeader.jsx';
import RichTextField from '../../RichTextField.jsx';
import type { BlogCategory } from '../types.js';
import type { PublicBlogCategoryOut } from '../../../../core/apiTypes/index.js';

export default function CategoryModal({ category, onClose }: { category: BlogCategory; onClose: () => void }) {
  const form = useAppForm({
    values: { name: category.name || '', description: category.description || '', header_text: category.header_text || '' },
    record: category.id,
    send: (values, { changes, opened }) => api<PublicBlogCategoryOut>(`/api/blog/categories/${category.id}`, {
      method: 'PATCH',
      body: JSON.stringify(Object.fromEntries(Object.entries(changes).map(([name, text]) => [name, text.trim()]))),
      opened,
    }),
    done: async () => {
      onClose();
      await refresh('/api/blog');
    },
  });
  return (
    <ModalDialog
      ariaLabelledBy="blog-cat-modal-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="blog-cat-modal-title">Live Edit: Category &amp; Custom Text</ModalHeader>
        <Form of={form} fields={{ header_text: 'live-cat-header' }}>
          <Field label="Category Name" className="gap-below" required>
            <input
              id="live-cat-name" {...form.register('name')}
            />
          </Field>
          <div className="field gap-below">
            <label htmlFor="live-cat-desc">Short Description</label>
            <input
              id="live-cat-desc"
              {...form.register('description')}
            />
          </div>
          <div className="gap-below">
            <RichTextField
              form={form}
              name="header_text"
              id="live-cat-header"
              label="Custom Header Text on Category Page"
              rows={6}
            />
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Saving…' : 'Save Category Text'}
            </BusyButton>
            <CloseDialogButton />
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
