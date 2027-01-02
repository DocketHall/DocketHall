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
import Field from '../../core/Field.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import { isAgendaFinalized } from './backlog/agendaRules.js';
import { api, formatDateOnly, todayIso } from '../../core/api.js';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import type { Agenda, AgendaItem, DocumentTemplate, UpdateAgenda } from './types.js';
import { useSpokenMessage } from '../../core/useSpokenMessage.js';
import { inWords, counted } from '../../core/words.js';
import { useAllBoards } from './AllBoards.jsx';
import NextNumberButton from './NextNumberButton.jsx';
import type {
  AdoptedToCodeOut,
  AgendaDetailOut,
  CodeAdminOut,
  DocTemplateOut,
  FiledInRecordsOut,
} from '../../core/apiTypes/index.js';

/** What each form for an item of an agenda is given. */
interface ItemFormProps {
  agenda: Agenda;
  item: AgendaItem;
}

/** A code chapter as `/api/codification/admin` lists it, with what the picker shows. */
interface CodeChapterChoice {
  id: number;
  code_prefix: string;
  title: string;
}

export function InlineTextDocForm({ agendaId, itemId, onUploaded }: { agendaId: number; itemId: number; onUploaded: UpdateAgenda }) {
  const form = useAppForm({
    values: { title: '', content: '' },
    blankAfter: true,
    send: ({ title, content }) => api<AgendaDetailOut>(`/api/agendas/${agendaId}/items/${itemId}/text-documents`, {
      method: 'POST',
      body: JSON.stringify({ title: title.trim(), content }),
    }),
    done: (updated) => onUploaded(updated),
  });

  return (
    <Form of={form} className="gap-above-sm">
      <Field label="Document title" className="gap-below" required>
        <input placeholder="Document title (e.g. Staff Report)" {...form.register('title')} />
      </Field>
      <Field label="Document text content" className="gap-below" required>
        <textarea rows={3} placeholder="Enter text content (will be converted to PDF in the packet)..." {...form.register('content')} />
      </Field>
      <BusyButton type="submit" className="btn sm" busy={form.busy}>Add Text Document</BusyButton>
    </Form>
  );
}

export function InlineTemplateDocForm({ agenda, item, onGenerated }: ItemFormProps & { onGenerated: UpdateAgenda }) {
  const allBoards = useAllBoards();
  const [templates, setTemplates] = useState<DocumentTemplate[]>([]);
  const [selectedTplId, setSelectedTplId] = useState('');
  const [loaded, setLoaded] = useState(false);
  // What the last template put into the form. It does not count as typing.
  const [start, setStart] = useState({ doc_kind: 'resolution', body: '' });
  const [tplMsg, setTplMsg] = useState('');
  useSpokenMessage(tplMsg);
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const form = useAppForm({
    values: { ...start, doc_number: item.ordinance_number || '', title: item.title || '', effective_date: '' },
    record: item.id,
    send: ({ doc_kind, doc_number, title, body, effective_date }) => {
      setTplMsg('');
      return api<AgendaDetailOut>(`/api/agendas/${agenda.id}/items/${item.id}/generate-document`, {
        method: 'POST',
        body: JSON.stringify({ doc_kind, doc_number: doc_number.trim(), title: title.trim(), body, effective_date }),
      });
    },
    done: (updated) => onGenerated(updated),
  });
  const docKind = useWatch({ control: form.control, name: 'doc_kind' });

  function fillFrom(template: DocumentTemplate) {
    const filled = { doc_kind: template.doc_kind || 'resolution', body: template.body_template || '' };
    setSelectedTplId(String(template.id));
    setStart(filled);
    form.set('doc_kind', filled.doc_kind);
    form.set('body', filled.body);
  }

  async function chooseTemplate(id: string) {
    const template = templates.find((t) => String(t.id) === id);
    if (!template) { setSelectedTplId(id); return; }
    const { body } = form.getValues();
    const typed = body.trim() && body !== start.body;
    if (typed && !(await askConfirm({
      title: `Replace the text with the template “${template.name}”?`,
      message: 'What you typed in Body is lost.',
      confirmLabel: 'Replace Text',
    }))) return;
    fillFrom(template);
  }

  async function ensureTemplates() {
    if (loaded) return;
    setLoaded(true);
    try {
      const list = await api<DocTemplateOut[]>('/api/agendas/doc-templates');
      setTemplates(list || []);
      if (list?.length && !form.getValues().body) fillFrom(list[0]);
    } catch (error) {
      setLoaded(false);
      form.setError(error);
    }
  }

  async function handleSaveAsNewTemplate() {
    const name = await askConfirm({
      title: 'Save as New Template',
      promptLabel: 'New template name',
      promptRequired: true,
      promptPlaceholder: 'e.g. Street Closure Resolution',
      promptDefault: form.getValues().title || 'Custom Template',
      confirmLabel: 'Save Template',
    });
    if (!name) return;
    const { doc_kind, body } = form.getValues();
    form.setError(null);
    setTplMsg('');
    try {
      const created = await api<DocTemplateOut>('/api/agendas/doc-templates', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          doc_kind,
          description: '',
          body_template: body,
        }),
      });
      setTemplates((prev) => [...prev, created]);
      setSelectedTplId(String(created.id));
      setStart({ doc_kind, body });
      setTplMsg(`Saved template "${created.name}".`);
    } catch (error) {
      form.setError(error);
    }
  }

  async function handleUpdateSelectedTemplate() {
    if (!selectedTplId) return;
    const { doc_kind, body } = form.getValues();
    form.setError(null);
    setTplMsg('');
    try {
      const updated = await api<DocTemplateOut>(`/api/agendas/doc-templates/${selectedTplId}`, {
        method: 'PATCH',
        body: JSON.stringify({ doc_kind, body_template: body }),
        opened: { body_template: templates.find((t) => String(t.id) === selectedTplId)?.body_template },
      });
      setTemplates((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setStart({ doc_kind, body });
      setTplMsg(`Updated template "${updated.name}".`);
    } catch (error) {
      form.setError(error);
    }
  }

  return (
    <>
    <Form
      of={form}
      fields={{ doc_kind: `tpl-sel-${item.id}`, body_template: `tpl-body-${item.id}` }}
      className="gap-above-sm box-pad surface"
      onFocus={ensureTemplates}
    >
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor={`tpl-sel-${item.id}`}>Template</label>
          <select
            id={`tpl-sel-${item.id}`}
            value={selectedTplId}
            onClick={ensureTemplates}
            onChange={(e) => chooseTemplate(e.target.value)}
          >
            <option value="">-- Choose template --</option>
            {templates.map((t) => (
              <option key={t.id} value={t.id}>{t.name} ({inWords('agenda_document', t.doc_kind)})</option>
            ))}
          </select>
        </div>
        <div className="field field-sm">
          <label htmlFor={`tpl-num-${item.id}`}>Document Number</label>
          <input id={`tpl-num-${item.id}`} placeholder="e.g. ORD-2026-04 or RES-2026-12" {...form.register('doc_number')} />
          {allBoards && (docKind === 'ordinance' || docKind === 'resolution') && (
            <NextNumberButton kind={docKind} day={agenda.meeting_date} onNumber={(number) => form.set('doc_number', number)} onError={form.setError} />
          )}
        </div>
        <div className="field field-sm">
          <label htmlFor={`tpl-date-${item.id}`}>Effective Date (optional)</label>
          <input id={`tpl-date-${item.id}`} type="date" {...form.register('effective_date')} />
        </div>
      </div>
      <Field label="Document Title" className="gap-below" required>
        <input id={`tpl-title-${item.id}`} {...form.register('title')} />
      </Field>
      <div className="field gap-below">
        <label htmlFor={`tpl-body-${item.id}`}>Body (supports {'{{city_name}}'}, {'{{doc_number}}'}, {'{{title}}'}, {'{{meeting_date}}'}, {'{{effective_date}}'}, {'{{passed_date}}'}, {'{{effective_clause}}'}, {'{{city_name_caps}}'})<RequiredMark /></label>
        <textarea id={`tpl-body-${item.id}`} rows={7} required {...form.register('body')} />
      </div>
      <div className="actions wraps">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          {form.busy ? 'Generating PDF…' : 'Generate & Attach PDF'}
        </BusyButton>
        {allBoards && selectedTplId && (
          <button type="button" className="btn sm" onClick={handleUpdateSelectedTemplate}>
            Update Selected Template
          </button>
        )}
        {allBoards && (
          <button type="button" className="btn sm" onClick={handleSaveAsNewTemplate}>
            Save as New Template
          </button>
        )}
      </div>
      {tplMsg && <div className="ok-msg">{tplMsg}</div>}
    </Form>
    {confirmDialog}
    </>
  );
}

export function AdoptToCodeForm({ agenda, item, onCodified }: ItemFormProps & { onCodified: UpdateAgenda }) {
  const [chapters, setChapters] = useState<CodeChapterChoice[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  useSpokenMessage(statusMsg);
  const form = useAppForm({
    values: {
      chapter_id: '',
      section_number: '',
      section_title: item.title || '',
      ordinance_number: item.ordinance_number || '',
      effective_date: agenda.meeting_date || '',
      // Blank on purpose: the agenda summary is not code text, and a blank body keeps an existing section's text.
      body: '',
    },
    record: item.id,
    send: ({ chapter_id, section_number, section_title, ordinance_number, effective_date, body }) => {
      setStatusMsg('');
      return api<AdoptedToCodeOut>(`/api/agendas/${agenda.id}/items/${item.id}/adopt-to-code`, {
        method: 'POST',
        body: JSON.stringify({
          chapter_id: Number(chapter_id),
          section_number: section_number.trim(),
          section_title: section_title.trim(),
          ordinance_number: ordinance_number.trim(),
          effective_date,
          body,
        }),
      });
    },
    done: async (res) => {
      setStatusMsg(`Code section ${res.section_number} ${res.action} and tagged with Ordinance ${res.ordinance_ref}.`);
      onCodified(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`));
    },
  });
  const effectiveDate = useWatch({ control: form.control, name: 'effective_date' });

  async function ensureChapters() {
    if (loaded) return;
    setLoaded(true);
    try {
      const res = await api<CodeAdminOut>('/api/codification/admin');
      const list = res?.chapters || [];
      setChapters(list);
    } catch (error) {
      setLoaded(false);
      form.setError(error);
    }
  }

  return (
    <Form of={form} className="gap-above-sm box-pad box-success" onFocus={ensureChapters}>
      <div className="row gap-below">
        <Field label="Code Chapter" className="field-sm" required>
          <select id={`agendaitemforms-code-chapter-${item.id}`} onClick={ensureChapters} {...form.register('chapter_id')}>
            <option value="">-- Select chapter --</option>
            {chapters.map((c) => (
              <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>
            ))}
          </select>
        </Field>
        <Field label="Section Number" className="field-sm" required>
          <input id={`agendaitemforms-section-number-${item.id}`} placeholder="e.g. 301.05" {...form.register('section_number')} />
        </Field>
        <Field label="Ordinance Number" className="field-sm" required>
          <input id={`agendaitemforms-ordinance-number-${item.id}`} placeholder="e.g. ORD-2026-04" {...form.register('ordinance_number')} />
        </Field>
      </div>
      <div className="row gap-below">
        <div className="field field-main">
          <label htmlFor={`agendaitemforms-code-section-title-${item.id}`}>Code Section Title</label>
          <input id={`agendaitemforms-code-section-title-${item.id}`} {...form.register('section_title')} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-effective-date-${item.id}`}>Effective Date</label>
          <input id={`agendaitemforms-effective-date-${item.id}`} type="date" {...form.register('effective_date')} />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor={`agendaitemforms-adopted-code-text-${item.id}`}>Adopted Code Text</label>
        <textarea aria-describedby={`agendaitemforms-adopted-hint-${item.id}`} id={`agendaitemforms-adopted-code-text-${item.id}`} rows={4} {...form.register('body')} />
        <span id={`agendaitemforms-adopted-hint-${item.id}`} className="muted small-text">Required for a new section. Leave blank to keep the text of an existing section.</span>
      </div>
      {effectiveDate > todayIso() && (
        <p role="status" className="box-pad box-warn gap-below">
          Residents see this text as soon as you adopt it, marked as not in effect until {formatDateOnly(effectiveDate)}. To keep the current text on the website until then, adopt it on that day.
        </p>
      )}
      <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Adopt &amp; Tag City Code</BusyButton>
      {statusMsg && <div className="ok-msg">{statusMsg}</div>}
    </Form>
  );
}

export function ArchiveToRecordsForm({ agenda, item, onArchived }: ItemFormProps & { onArchived: UpdateAgenda }) {
  const finalized = isAgendaFinalized(agenda);
  const [statusMsg, setStatusMsg] = useState('');
  useSpokenMessage(statusMsg);
  const form = useAppForm({
    values: {
      category: 'Resolution',
      doc_number: item.ordinance_number || '',
      title: item.title || '',
      counterparty: '',
      effective_date: agenda.meeting_date || '',
      expiration_date: '',
      is_public: finalized,
    },
    record: item.id,
    send: ({ category, doc_number, title, counterparty, effective_date, expiration_date, is_public }) => {
      setStatusMsg('');
      return api<FiledInRecordsOut>(`/api/agendas/${agenda.id}/items/${item.id}/archive-to-records`, {
        method: 'POST',
        body: JSON.stringify({
          category,
          doc_number: doc_number.trim(),
          title: title.trim(),
          counterparty: counterparty.trim(),
          effective_date,
          expiration_date,
          is_public: finalized && is_public,
        }),
      });
    },
    done: async (res) => {
      setStatusMsg(`Archived "${res.title}" to Public Records (${res.category}, ${counted(res.copied_files, 'attached file')} copied).`);
      onArchived(await api<AgendaDetailOut>(`/api/agendas/${agenda.id}`));
    },
  });

  return (
    <Form of={form} className="gap-above-sm box-pad box-info">
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-record-category-${item.id}`}>Record Category</label>
          <select id={`agendaitemforms-record-category-${item.id}`} {...form.register('category')}>
            <option value="Resolution">Resolution</option>
            <option value="Contract">Contract</option>
            <option value="Agreement">Agreement</option>
            <option value="Ordinance">Ordinance</option>
            <option value="Policy">Policy</option>
            <option value="Financial">Financial</option>
            <option value="Deed / Easement">Deed / Easement</option>
            <option value="Other">Other</option>
          </select>
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-document-number-${item.id}`}>Document Number</label>
          <input id={`agendaitemforms-document-number-${item.id}`} placeholder="e.g. RES-2026-09 or CTR-2026-04" {...form.register('doc_number')} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-counterparty-vendor-optional-${item.id}`}>Counterparty / Vendor (optional)</label>
          <input id={`agendaitemforms-counterparty-vendor-optional-${item.id}`} placeholder="e.g. Heartland Electric" {...form.register('counterparty')} />
        </div>
      </div>
      <div className="row gap-below">
        <Field label="Record Title" className="field-main" required>
          <input id={`agendaitemforms-record-title-${item.id}`} {...form.register('title')} />
        </Field>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-effective-date-2-${item.id}`}>Effective Date</label>
          <input id={`agendaitemforms-effective-date-2-${item.id}`} type="date" {...form.register('effective_date')} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-expiration-date-optional-${item.id}`}>Expiration Date (optional)</label>
          <input id={`agendaitemforms-expiration-date-optional-${item.id}`} type="date" {...form.register('expiration_date')} />
        </div>
      </div>
      <div className="between">
        <label className="check-option">
          <input
            type="checkbox"
            disabled={!finalized}
            aria-describedby={finalized ? undefined : `agendaitemforms-publish-hint-${item.id}`}
            {...form.register('is_public')}
            className="fit-width"
          />
          <span>Publish to Public Records portal</span>
        </label>
        {!finalized && (
          <span id={`agendaitemforms-publish-hint-${item.id}`} className="muted fine-print">Items can be published once the agenda is published.</span>
        )}
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          {form.busy ? 'Archiving…' : 'Archive to Public Records'}
        </BusyButton>
      </div>
      {statusMsg && <div className="ok-msg">{statusMsg}</div>}
    </Form>
  );
}

