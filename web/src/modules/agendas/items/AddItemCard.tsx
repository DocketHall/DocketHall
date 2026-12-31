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

import React, { useRef, useState } from 'react';
import Field from '../../../core/Field.jsx';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import FileInput from '../../../core/FileInput.jsx';
import FormError from '../../../core/FormError.jsx';
import { useToast } from '../../../core/toast.jsx';
import { uploadFile } from '../../../core/uploadFile.js';
import { warnUploadCheck } from '../../../core/warnPdf.js';
import MoreDetails from '../MoreDetails.jsx';
import { IMAGE_DOC_RE } from './ImageDescription.jsx';
import type { FormEvent, RefObject } from 'react';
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

const BLANK = { title: '', description: '', presenter: '', recommended_motion: '', fiscal_impact: '', revision_status: '' };

/** Section, title and a file are enough for most items. The section stays for the next one. */
export default function AddItemCard({ agenda, onAgendaUpdated, onOpenImportDialog, late = false, headingRef }: AddItemCardProps) {
  const [section, setSection] = useState('');
  const [fields, setFields] = useState(BLANK);
  const [file, setFile] = useState<File | null>(null);
  const [alt, setAlt] = useState('');
  const [formErr, setFormErr] = useState<unknown>(null);
  const [adding, setAdding] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const showToast = useToast();
  const set = (name: keyof typeof BLANK) => (e: { target: { value: string } }) => {
    const { value } = e.target;
    setFields((cur) => ({ ...cur, [name]: value }));
  };
  const picture = Boolean(file && IMAGE_DOC_RE.test(file.name));

  const attach = async (itemId: number, chosen: File) => {
    const { upload_check: check, ...updated } = await uploadFile<AgendaDetailOut>(
      `/api/agendas/${agenda.id}/items/${itemId}/documents`, chosen, picture && alt.trim() ? { alt_text: alt.trim() } : {},
    );
    onAgendaUpdated(updated);
    warnUploadCheck(check, chosen, showToast);
  };

  const handleAddItem = async (e: FormEvent) => {
    e.preventDefault();
    if (adding) return;
    if (late && picture && !alt.trim()) {
      setFormErr('Describe the picture. This agenda is published, so residents see it at once.');
      return;
    }
    setFormErr(null);
    setAdding(true);
    try {
      const sent = Object.fromEntries(Object.entries({ ...fields, section }).map(([name, value]) => [name, value.trim()]));
      const { new_item_id: lateId, ...updated } = await api<AgendaDetailOut>(`/api/agendas/${agenda.id}/${late ? 'late-items' : 'items'}`, {
        method: 'POST', body: JSON.stringify(sent),
      });
      const before = new Set((agenda.items || []).map((i) => i.id));
      const itemId = lateId ?? updated.items.find((i) => !before.has(i.id))?.id;
      setFields(BLANK);
      onAgendaUpdated(updated);
      announce(`Added item ${sent.title}`);
      if (file && itemId) {
        try {
          await attach(itemId, file);
        } catch (err) {
          // What a failed request or upload throws is an Error.
          setFormErr(new Error(`"${sent.title}" was added, but not its file: ${(err as Error).message} Attach the file to the item below.`));
        }
      }
      setFile(null);
      setAlt('');
      if (fileRef.current) fileRef.current.value = '';
    } catch (err) {
      setFormErr(err);
    } finally {
      setAdding(false);
    }
  };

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
      <form onSubmit={handleAddItem}>
        <div className="row">
          <div className="field field-sm">
            <label htmlFor="item-section">Section</label>
            <input id="item-section" list="agenda-sections-datalist" placeholder="e.g. Consent" value={section} onChange={(e) => setSection(e.target.value)} />
          </div>
          <Field label="Item Title" className="field-main" required>
            <input id="item-title" placeholder="e.g. Approval of Minutes" value={fields.title} onChange={set('title')} />
          </Field>
          <div className="field full-basis">
            <label htmlFor="item-new-file">File (optional)</label>
            <FileInput id="item-new-file" ref={fileRef} kind="agenda_file" onChange={(e) => setFile(e.target.files?.[0] || null)} />
          </div>
          {picture && (
            <div className="field full-basis">
              <label htmlFor="item-new-alt">What the picture shows</label>
              <input id="item-new-alt" maxLength={2000} placeholder="For people who cannot see it; needed before publishing" value={alt} onChange={(e) => setAlt(e.target.value)} />
            </div>
          )}
        </div>
        <MoreDetails label="More details (summary, presenter, motion, cost)" className="gap-above-sm gap-below" open={Boolean(formErr) && Object.entries(fields).some(([name, value]) => name !== 'title' && value)}>
          <div className="row gap-above-sm">
            <div className="field field-main">
              <label htmlFor="item-desc">Summary / Notes (optional)</label>
              <input id="item-desc" placeholder="Brief summary or notes" value={fields.description} onChange={set('description')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="item-presenter">Presenter (optional)</label>
              <input id="item-presenter" placeholder="e.g. City Engineer" value={fields.presenter} onChange={set('presenter')} />
            </div>
            <div className="field field-main">
              <label htmlFor="item-motion">Recommended Motion (optional)</label>
              <input id="item-motion" placeholder="e.g. Move to approve Resolution 2026-14" value={fields.recommended_motion} onChange={set('recommended_motion')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="item-fiscal">Fiscal Impact (optional)</label>
              <input id="item-fiscal" placeholder="e.g. $25,000 General Fund" value={fields.fiscal_impact} onChange={set('fiscal_impact')} />
            </div>
          </div>
        </MoreDetails>
        <BusyButton type="submit" className="btn primary" busy={adding}>{late ? 'Add Late Item' : 'Add Item'}</BusyButton>
        <FormError error={formErr} fields={{ title: 'item-title', description: 'item-desc', section: 'item-section', presenter: 'item-presenter', recommended_motion: 'item-motion', fiscal_impact: 'item-fiscal', alt_text: 'item-new-alt' }} />
      </form>
    </div>
  );
}
