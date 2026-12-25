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

import React, { type FormEventHandler } from 'react';
import type { CategoryModalForm, ModalSetter } from '../types.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import ModalDialog from '../../../../core/ModalDialog.jsx';
import ModalHeader from '../../../../core/ModalHeader.jsx';
import RichTextEditor from '../../../../core/RichTextEditor.jsx';

interface CategoryModalProps {
  catModal: CategoryModalForm;
  setCatModal: ModalSetter<CategoryModalForm>;
  saveCatModal: FormEventHandler<HTMLFormElement>;
  modalBusy: boolean;
  modalErr: string;
}

export default function CategoryModal({ catModal, setCatModal, saveCatModal, modalBusy, modalErr }: CategoryModalProps) {
  return (
    <ModalDialog
      ariaLabelledBy="blog-cat-modal-title"
      onClose={() => setCatModal(null)}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="blog-cat-modal-title" onClose={() => setCatModal(null)}>Live Edit: Category &amp; Custom Text</ModalHeader>
        <form onSubmit={saveCatModal}>
          <div className="field gap-below">
            <label htmlFor="live-cat-name">Category Name *</label>
            <input
              id="live-cat-name"
              required
              value={catModal.name}
              onChange={(e) => { const { value } = e.target; setCatModal((m) => ({ ...m, name: value })); }}
            />
          </div>
          <div className="field gap-below">
            <label htmlFor="live-cat-desc">Short Description</label>
            <input
              id="live-cat-desc"
              value={catModal.description}
              onChange={(e) => { const { value } = e.target; setCatModal((m) => ({ ...m, description: value })); }}
            />
          </div>
          <div className="gap-below">
            <RichTextEditor
              id="live-cat-header"
              label="Custom Header Text on Category Page"
              rows={6}
              value={catModal.header_text}
              onChange={(next: string) => setCatModal((m) => ({ ...m, header_text: next }))}
            />
          </div>
          {modalErr && <div className="error-msg gap-below" role="alert">{modalErr}</div>}
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={modalBusy}>
              {modalBusy ? 'Saving…' : 'Save Category Text'}
            </BusyButton>
            <button type="button" className="btn" onClick={() => setCatModal(null)}>Cancel</button>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
