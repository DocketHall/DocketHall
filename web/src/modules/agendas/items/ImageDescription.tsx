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
import { api } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import { useAppForm } from '../../../core/form.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import type { AgendaDoc, UpdateAgenda } from '../types.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

export const IMAGE_DOC_RE = /\.(png|jpe?g)$/i;

interface ImageDescriptionProps {
  doc: AgendaDoc;
  url: string;
  onSaved: UpdateAgenda;
}

/** The description a picture attachment needs before the agenda can be finalized or scheduled. */
export function ImageDescription({ doc, url, onSaved }: ImageDescriptionProps) {
  const id = `doc-alt-${doc.id}`;
  const form = useAppForm({
    values: { alt_text: doc.alt_text || '' },
    record: doc.id,
    send: ({ alt_text }, { opened }) => api<AgendaDetailOut>(url, { method: 'PATCH', body: JSON.stringify({ alt_text: alt_text.trim() }), opened }),
    done: (updated) => {
      onSaved(updated);
      announce(`Image description saved for ${doc.title}`);
    },
  });

  return (
    <Form of={form} className="row full-basis">
      <div className="field field-md">
        <label htmlFor={id}>Image description<span className="sr-only"> for {doc.title}</span></label>
        <input id={id} maxLength={2000} {...form.register('alt_text')} />
        {!doc.alt_text && <span className="muted small-text">Needed before this agenda can be published.</span>}
      </div>
      <BusyButton type="submit" className="btn sm" aria-label={`Save description: ${doc.title}`} busy={form.busy}>
        Save description
      </BusyButton>
    </Form>
  );
}
