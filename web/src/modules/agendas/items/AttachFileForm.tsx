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
import { useWatch } from 'react-hook-form';
import BusyButton from '../../../core/BusyButton.jsx';
import FileInput from '../../../core/FileInput.jsx';
import Form from '../../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import RequiredMark from '../../../core/RequiredMark.jsx';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';
import type useItemUpload from './useItemUpload.js';
import type { AgendaItem } from '../types.js';

type AttachFileFormProps = ReturnType<typeof useItemUpload> & { item: AgendaItem };

const BLANK = { title: '', file: [] as ArrayLike<File>, alt_text: '' };

export default function AttachFileForm({ item, uploading, upload }: AttachFileFormProps) {
  const form = useAppForm({
    values: BLANK,
    record: item.id,
    blankAfter: true,
    send: async ({ title, file: { 0: file }, alt_text }) => {
      if (!file || uploading) return NOT_SENT;
      const fields = { title: title.trim(), alt_text: IMAGE_DOC_RE.test(file.name) ? alt_text.trim() : '' };
      return upload([file], Object.fromEntries(Object.entries(fields).filter(([, value]) => value)));
    },
  });
  const chosen = useWatch({ control: form.control, name: 'file' });
  const busy = uploading || form.busy;

  return (
    <Form of={form} className="row gap-above-sm">
      <div className="field field-md">
        <label className="labelled-field">
          <span>Document title (optional)</span>
          <input aria-label={`Document title (optional) for ${item.title}`} placeholder="Document title (optional — defaults to filename)" {...form.register('title')} />
        </label>
      </div>
      <div className="field">
        <label htmlFor={`item-file-${item.id}`} className="small-text">Attachment file<RequiredMark /><span className="sr-only"> for {item.title}</span></label>
        <FileInput id={`item-file-${item.id}`} kind="agenda_file" required {...form.register('file')} />
      </div>
      {IMAGE_DOC_RE.test(chosen[0]?.name || '') && (
        <div className="field full-basis">
          <label htmlFor={`item-alt-${item.id}`}>Image description</label>
          <input id={`item-alt-${item.id}`} maxLength={2000} placeholder="What the picture shows; needed before publishing" {...form.register('alt_text')} />
        </div>
      )}
      <BusyButton type="submit" className="btn sm" aria-label={`${busy ? 'Uploading…' : 'Upload Document'}: ${item.title}`} busy={busy}>
        {busy ? 'Uploading…' : 'Upload Document'}
      </BusyButton>
    </Form>
  );
}
