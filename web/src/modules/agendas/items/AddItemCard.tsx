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
import { useWatch } from 'react-hook-form';
import Field from '../../../core/Field.jsx';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FileInput from '../../../core/FileInput.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import { uploadFile } from '../../../core/uploadFile.js';
import { warnUploadCheck } from '../../../core/warnPdf.js';
import MoreDetails from '../MoreDetails.jsx';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';
import type { RefObject } from 'react';
import type { Agenda, UpdateAgenda } from '../types.js';
import { announce } from '../../../core/announce.js';
import type { AgendaDetailOut } from '../../../core/apiTypes/index.js';

interface AddItemCardProps {
  agenda: Agenda;
  onAgendaUpdated: UpdateAgenda;
  onOpenImportDialog?: () => void;
  /** The agenda is published: the server asks why, and tells subscribers. */
  late?: boolean;
  headingRef?: RefObject<HTMLHeadingElement | null>;
}

const isPicture = (file?: File) => IMAGE_DOC_RE.test(file?.name || '');

/** Section, title and a file are enough for most items. The section stays for the next one. */
export default function AddItemCard({ agenda, onAgendaUpdated, onOpenImportDialog, late = false, headingRef }: AddItemCardProps) {
  const [section, setSection] = useState('');
  const showToast = useToast();

  const attach = async (itemId: number, file: File, alt: string) => {
    const { upload_check: check, ...updated } = await uploadFile<AgendaDetailOut>(
      `/api/agendas/${agenda.id}/items/${itemId}/documents`, file, isPicture(file) && alt ? { alt_text: alt } : {},
    );
    onAgendaUpdated(updated);
    warnUploadCheck(check, file, showToast);
  };

  const form = useAppForm({
    values: {
      section, title: '', description: '', presenter: '', recommended_motion: '', fiscal_impact: '', revision_status: '',
      file: [] as ArrayLike<File>, alt_text: '',
    },
    blankAfter: true,
    send: async ({ file: { 0: file }, alt_text, ...fields }) => {
      if (late && isPicture(file) && !alt_text.trim()) {
        throw new Error('Describe the picture. This agenda is published, so residents see it at once.');
      }
      const sent = Object.fromEntries(Object.entries(fields).map(([name, value]) => [name, value.trim()]));
      const { new_item_id: lateId, ...updated } = await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/${late ? 'late-items' : 'items'}`, {
        method: 'POST', body: JSON.stringify(sent),
      });
      const before = new Set((agenda.items || []).map((i) => i.id));
      return { updated, itemId: lateId ?? updated.items.find((i) => !before.has(i.id))?.id, file };
    },
    done: async ({ updated, itemId, file }, sent) => {
      const title = sent.title.trim();
      setSection(sent.section);
      onAgendaUpdated(updated);
      announce(`Added item ${title}`);
      if (!file || !itemId) return;
      try {
        await attach(itemId, file, sent.alt_text.trim());
      } catch (err) {
        // What a failed request or upload throws is an Error.
        throw new Error(`"${title}" was added, but not its file: ${(err as Error).message} Attach the file to the item below.`, { cause: err });
      }
    },
  });
  const chosen = useWatch({ control: form.control, name: 'file' });
  const details = useWatch({ control: form.control, name: ['description', 'presenter', 'recommended_motion', 'fiscal_impact'] });

  return (
    <div className="card">
      <div className="between gap-below">
        <h2 ref={headingRef} className="flush">{late ? 'Add a Late Item' : 'Add an Item'}</h2>
        {onOpenImportDialog && (
          <button type="button" className="link-btn small-text" onClick={onOpenImportDialog}>
            Import from Another Agenda…
          </button>
        )}
      </div>
      {late && <p className="muted flush-top">This agenda is published. You will be asked why the item is late, and subscribers are told.</p>}
      <Form of={form}>
        <div className="row">
          <div className="field field-sm">
            <label htmlFor="item-section">Section</label>
            <input id="item-section" list="agenda-sections-datalist" placeholder="e.g. Consent" {...form.register('section')} />
          </div>
          <Field label="Item Title" className="field-main" required>
            <input id="item-title" placeholder="e.g. Approval of Minutes" {...form.register('title')} />
          </Field>
          <div className="field full-basis">
            <label htmlFor="item-new-file">File (optional)</label>
            <FileInput id="item-new-file" kind="agenda_file" {...form.register('file')} />
          </div>
          {isPicture(chosen[0]) && (
            <div className="field full-basis">
              <label htmlFor="item-new-alt">What the picture shows</label>
              <input id="item-new-alt" maxLength={2000} placeholder="For people who cannot see it; needed before publishing" {...form.register('alt_text')} />
            </div>
          )}
        </div>
        <MoreDetails label="More details (summary, presenter, motion, cost)" className="gap-above-sm gap-below" open={Boolean(form.error) && details.some(Boolean)}>
          <div className="row gap-above-sm">
            <div className="field field-main">
              <label htmlFor="item-desc">Summary / Notes (optional)</label>
              <input id="item-desc" placeholder="Brief summary or notes" {...form.register('description')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="item-presenter">Presenter (optional)</label>
              <input id="item-presenter" placeholder="e.g. City Engineer" {...form.register('presenter')} />
            </div>
            <div className="field field-main">
              <label htmlFor="item-motion">Recommended Motion (optional)</label>
              <input id="item-motion" placeholder="e.g. Move to approve Resolution 2026-14" {...form.register('recommended_motion')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="item-fiscal">Fiscal Impact (optional)</label>
              <input id="item-fiscal" placeholder="e.g. $25,000 General Fund" {...form.register('fiscal_impact')} />
            </div>
          </div>
        </MoreDetails>
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{late ? 'Add Late Item' : 'Add Item'}</BusyButton>
      </Form>
    </div>
  );
}
