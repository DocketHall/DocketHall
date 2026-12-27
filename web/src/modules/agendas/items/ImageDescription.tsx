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

import React, { useState } from 'react';
import { api } from '../../../core/api.js';
import { announce } from '../../../core/announce.js';
import { useRowDraft } from '../../../core/useRowDraft.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import type { AgendaDoc, UpdateAgenda } from '../types.js';

export const IMAGE_DOC_RE = /\.(png|jpe?g)$/i;

interface ImageDescriptionProps {
  doc: AgendaDoc;
  url: string;
  onSaved: UpdateAgenda;
}

/** The description a picture attachment needs before the agenda can be finalized or scheduled. */
export function ImageDescription({ doc, url, onSaved }: ImageDescriptionProps) {
  const draft = useRowDraft(doc.alt_text || '');
  const [error, setError] = useState<Error | null>(null);
  const [saving, setSaving] = useState(false);
  const id = `doc-alt-${doc.id}`;

  return (
    <form
      className="row full-basis"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        setSaving(true);
        try {
          onSaved(await api(url, { method: 'PATCH', body: JSON.stringify({ alt_text: draft.value.trim() }), opened: { alt_text: draft.was } }));
          announce(`Image description saved for ${doc.title}`);
        } catch (err) {
          // What a failed request or upload throws is an Error.
          setError(err as Error);
        } finally {
          setSaving(false);
        }
      }}
    >
      <FormError error={error} fields={{ alt_text: id }} />
      <div className="field field-md">
        <label htmlFor={id}>Image description<span className="sr-only"> for {doc.title}</span></label>
        <input id={id} value={draft.value} maxLength={2000} onChange={(e) => draft.set(e.target.value)} />
        {!doc.alt_text && <span className="muted small-text">Needed before this agenda can be published.</span>}
      </div>
      <BusyButton type="submit" className="btn sm" aria-label={`Save description: ${doc.title}`} busy={saving}>
        Save description
      </BusyButton>
    </form>
  );
}
