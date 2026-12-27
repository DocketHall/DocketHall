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
import { isAgendaFinalized } from './backlog/agendaRules.js';
import { api, formatDateOnly, todayIso } from '../../core/api.js';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import type { Agenda, AgendaItem, DocumentTemplate, UpdateAgenda } from './types.js';
import { useSpokenMessage } from '../../core/useSpokenMessage.js';
import { inWords } from '../../core/words.js';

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
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [err, setErr] = useState<unknown>('');
  const [busy, setBusy] = useState(false);

  return (
    <form
      className="gap-above-sm"
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        setErr('');
        setBusy(true);
        try {
          const updated = await api(`/api/agendas/${agendaId}/items/${itemId}/text-documents`, {
            method: 'POST',
            body: JSON.stringify({ title: title.trim(), content: body }),
          });
          setTitle('');
          setBody('');
          onUploaded(updated);
        } catch (error) {
          setErr(error);
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="field gap-below">
        <label htmlFor={`textdoc-title-${itemId}`}>Document title (required)</label>
        <input id={`textdoc-title-${itemId}`} placeholder="Document title (e.g. Staff Report)" required value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field gap-below">
        <label htmlFor={`textdoc-body-${itemId}`}>Document text content (required)</label>
        <textarea id={`textdoc-body-${itemId}`} rows={3} placeholder="Enter text content (will be converted to PDF in the packet)..." required value={body} onChange={(e) => setBody(e.target.value)} />
      </div>
      <BusyButton type="submit" className="btn sm" busy={busy}>Add Text Document</BusyButton>
      <FormError error={err} fields={{ title: `textdoc-title-${itemId}`, content: `textdoc-body-${itemId}` }} />
    </form>
  );
}

export function InlineTemplateDocForm({ agenda, item, onGenerated }: ItemFormProps & { onGenerated: UpdateAgenda }) {
  const [templates, setTemplates] = useState<DocumentTemplate[]>([]);
  const [selectedTplId, setSelectedTplId] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [docKind, setDocKind] = useState('resolution');
  const [docNumber, setDocNumber] = useState(item.ordinance_number || '');
  const [title, setTitle] = useState(item.title || '');
  const [effectiveDate, setEffectiveDate] = useState('');
  const [body, setBody] = useState('');
  // What is in the box now, for the templates that load while someone types, and the text a template put there.
  const bodyRef = useRef('');
  const templateTextRef = useRef('');
  const [busy, setBusy] = useState(false);
  const [tplMsg, setTplMsg] = useState('');
  const [err, setErr] = useState<unknown>('');
  useSpokenMessage(tplMsg);
  const { askConfirm, confirmDialog } = useConfirmDialog();

  function changeBody(text: string) {
    bodyRef.current = text;
    setBody(text);
  }

  function fillFrom(template: DocumentTemplate) {
    templateTextRef.current = template.body_template || '';
    setSelectedTplId(String(template.id));
    setDocKind(template.doc_kind || 'resolution');
    changeBody(templateTextRef.current);
  }

  async function chooseTemplate(id: string) {
    const template = templates.find((t) => String(t.id) === id);
    if (!template) { setSelectedTplId(id); return; }
    const typed = bodyRef.current.trim() && bodyRef.current !== templateTextRef.current;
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
      const list = await api('/api/agendas/doc-templates');
      setTemplates(list || []);
      if (list?.length && !bodyRef.current) fillFrom(list[0]);
    } catch (error) {
      setLoaded(false);
      setErr(error);
    }
  }

  async function handleSaveAsNewTemplate() {
    const name = await askConfirm({
      title: 'Save as New Template',
      promptLabel: 'New template name (required)',
      promptRequired: true,
      promptPlaceholder: 'e.g. Street Closure Resolution',
      promptDefault: title || 'Custom Template',
      confirmLabel: 'Save Template',
    });
    if (!name || !name.trim()) return;
    setErr('');
    setTplMsg('');
    try {
      const created = await api('/api/agendas/doc-templates', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          doc_kind: docKind,
          description: '',
          body_template: body,
        }),
      });
      setTemplates((prev) => [...prev, created]);
      setSelectedTplId(String(created.id));
      templateTextRef.current = body;
      setTplMsg(`Saved template "${created.name}".`);
    } catch (error) {
      setErr(error);
    }
  }

  async function handleUpdateSelectedTemplate() {
    if (!selectedTplId) return;
    setErr('');
    setTplMsg('');
    try {
      const updated = await api(`/api/agendas/doc-templates/${selectedTplId}`, {
        method: 'PATCH',
        body: JSON.stringify({ doc_kind: docKind, body_template: body }),
        opened: { body_template: templates.find((t) => String(t.id) === selectedTplId)?.body_template },
      });
      setTemplates((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      templateTextRef.current = body;
      setTplMsg(`Updated template "${updated.name}".`);
    } catch (error) {
      setErr(error);
    }
  }

  return (
    <>
    <form
      className="gap-above-sm box-pad surface"
      onFocus={ensureTemplates}
      onSubmit={async (e) => {
        e.preventDefault();
        setErr('');
        setTplMsg('');
        setBusy(true);
        try {
          const updated = await api(`/api/agendas/${agenda.id}/items/${item.id}/generate-document`, {
            method: 'POST',
            body: JSON.stringify({
              doc_kind: docKind,
              doc_number: docNumber.trim(),
              title: title.trim(),
              body,
              effective_date: effectiveDate.trim(),
            }),
          });
          onGenerated(updated);
        } catch (error) {
          setErr(error);
        } finally {
          setBusy(false);
        }
      }}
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
          <input id={`tpl-num-${item.id}`} placeholder="e.g. ORD-2026-04 or RES-2026-12" value={docNumber} onChange={(e) => setDocNumber(e.target.value)} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`tpl-date-${item.id}`}>Effective Date (optional)</label>
          <input id={`tpl-date-${item.id}`} type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor={`tpl-title-${item.id}`}>Document Title (required)</label>
        <input id={`tpl-title-${item.id}`} required value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field gap-below">
        <label htmlFor={`tpl-body-${item.id}`}>Body (supports {'{{city_name}}'}, {'{{doc_number}}'}, {'{{title}}'}, {'{{meeting_date}}'}, {'{{effective_date}}'}, {'{{passed_date}}'}, {'{{effective_clause}}'}, {'{{city_name_caps}}'}) (required)</label>
        <textarea id={`tpl-body-${item.id}`} rows={7} required value={body} onChange={(e) => changeBody(e.target.value)} />
      </div>
      <div className="actions wraps">
        <BusyButton type="submit" className="btn sm primary" busy={busy}>
          {busy ? 'Generating PDF…' : 'Generate & Attach PDF'}
        </BusyButton>
        {selectedTplId && (
          <button type="button" className="btn sm" onClick={handleUpdateSelectedTemplate}>
            Update Selected Template
          </button>
        )}
        <button type="button" className="btn sm" onClick={handleSaveAsNewTemplate}>
          Save as New Template
        </button>
      </div>
      {tplMsg && <div className="ok-msg">{tplMsg}</div>}
      <FormError error={err} fields={{ doc_kind: `tpl-sel-${item.id}`, doc_number: `tpl-num-${item.id}`, title: `tpl-title-${item.id}`, body: `tpl-body-${item.id}`, body_template: `tpl-body-${item.id}`, effective_date: `tpl-date-${item.id}` }} />
    </form>
    {confirmDialog}
    </>
  );
}

export function AdoptToCodeForm({ agenda, item, onCodified }: ItemFormProps & { onCodified: UpdateAgenda }) {
  const [chapters, setChapters] = useState<CodeChapterChoice[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [chapterId, setChapterId] = useState('');
  const [sectionNumber, setSectionNumber] = useState('');
  const [sectionTitle, setSectionTitle] = useState(item.title || '');
  const [ordinanceNumber, setOrdinanceNumber] = useState(item.ordinance_number || '');
  const [effectiveDate, setEffectiveDate] = useState(agenda.meeting_date || '');
  // Blank on purpose: the agenda summary is not code text, and a blank body keeps an existing section's text.
  const [body, setBody] = useState('');
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  useSpokenMessage(statusMsg);
  const [err, setErr] = useState<unknown>('');

  async function ensureChapters() {
    if (loaded) return;
    setLoaded(true);
    try {
      const res = await api('/api/codification/admin');
      const list = res?.chapters || [];
      setChapters(list);
    } catch (error) {
      setLoaded(false);
      setErr(error);
    }
  }

  return (
    <form
      className="gap-above-sm box-pad box-success"
      onFocus={ensureChapters}
      onSubmit={async (e) => {
        e.preventDefault();
        setErr('');
        setStatusMsg('');
        if (busy) return;
        setBusy(true);
        try {
          const res = await api(`/api/agendas/${agenda.id}/items/${item.id}/adopt-to-code`, {
            method: 'POST',
            body: JSON.stringify({
              chapter_id: Number(chapterId),
              section_number: sectionNumber.trim(),
              section_title: sectionTitle.trim(),
              ordinance_number: ordinanceNumber.trim(),
              effective_date: effectiveDate.trim(),
              body,
            }),
          });
          setStatusMsg(`Code section ${res.section_number} ${res.action} and tagged with Ordinance ${res.ordinance_ref}.`);
          onCodified(await api(`/api/agendas/${agenda.id}`));
        } catch (error) {
          setErr(error);
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-code-chapter-${item.id}`}>Code Chapter (required)</label>
          <select id={`agendaitemforms-code-chapter-${item.id}`} required value={chapterId} onClick={ensureChapters} onChange={(e) => setChapterId(e.target.value)}>
            <option value="">-- Select chapter --</option>
            {chapters.map((c) => (
              <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>
            ))}
          </select>
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-section-number-${item.id}`}>Section Number (required)</label>
          <input id={`agendaitemforms-section-number-${item.id}`} required placeholder="e.g. 301.05" value={sectionNumber} onChange={(e) => setSectionNumber(e.target.value)} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-ordinance-number-${item.id}`}>Ordinance Number (required)</label>
          <input id={`agendaitemforms-ordinance-number-${item.id}`} required placeholder="e.g. ORD-2026-04" value={ordinanceNumber} onChange={(e) => setOrdinanceNumber(e.target.value)} />
        </div>
      </div>
      <div className="row gap-below">
        <div className="field field-main">
          <label htmlFor={`agendaitemforms-code-section-title-${item.id}`}>Code Section Title</label>
          <input id={`agendaitemforms-code-section-title-${item.id}`} value={sectionTitle} onChange={(e) => setSectionTitle(e.target.value)} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-effective-date-${item.id}`}>Effective Date</label>
          <input id={`agendaitemforms-effective-date-${item.id}`} type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor={`agendaitemforms-adopted-code-text-${item.id}`}>Adopted Code Text</label>
        <textarea aria-describedby={`agendaitemforms-adopted-hint-${item.id}`} id={`agendaitemforms-adopted-code-text-${item.id}`} rows={4} value={body} onChange={(e) => setBody(e.target.value)} />
        <span id={`agendaitemforms-adopted-hint-${item.id}`} className="muted small-text">Required for a new section. Leave blank to keep the text of an existing section.</span>
      </div>
      {effectiveDate > todayIso() && (
        <p role="status" className="box-pad box-warn gap-below">
          Residents see this text as soon as you adopt it, marked as not in effect until {formatDateOnly(effectiveDate)}. To keep the current text on the website until then, adopt it on that day.
        </p>
      )}
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Adopt &amp; Tag City Code</BusyButton>
      {statusMsg && <div className="ok-msg">{statusMsg}</div>}
      <FormError error={err} fields={{ chapter_id: `agendaitemforms-code-chapter-${item.id}`, section_number: `agendaitemforms-section-number-${item.id}`, ordinance_number: `agendaitemforms-ordinance-number-${item.id}`, section_title: `agendaitemforms-code-section-title-${item.id}`, effective_date: `agendaitemforms-effective-date-${item.id}`, body: `agendaitemforms-adopted-code-text-${item.id}` }} />
    </form>
  );
}

export function ArchiveToRecordsForm({ agenda, item, onArchived }: ItemFormProps & { onArchived: UpdateAgenda }) {
  const [category, setCategory] = useState('Resolution');
  const [docNumber, setDocNumber] = useState(item.ordinance_number || '');
  const [title, setTitle] = useState(item.title || '');
  const [counterparty, setCounterparty] = useState('');
  const [effectiveDate, setEffectiveDate] = useState(agenda.meeting_date || '');
  const [expirationDate, setExpirationDate] = useState('');
  const finalized = isAgendaFinalized(agenda);
  const [publishChoice, setIsPublic] = useState(true);
  const isPublic = finalized && publishChoice;
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  useSpokenMessage(statusMsg);
  const [err, setErr] = useState<unknown>('');

  return (
    <form
      className="gap-above-sm box-pad box-info"
      onSubmit={async (e) => {
        e.preventDefault();
        setErr('');
        setStatusMsg('');
        setBusy(true);
        try {
          const res = await api(`/api/agendas/${agenda.id}/items/${item.id}/archive-to-records`, {
            method: 'POST',
            body: JSON.stringify({
              category,
              doc_number: docNumber.trim(),
              title: title.trim(),
              counterparty: counterparty.trim(),
              effective_date: effectiveDate.trim(),
              expiration_date: expirationDate.trim(),
              is_public: isPublic,
            }),
          });
          setStatusMsg(`Archived "${res.title}" to Public Records (${res.category}, ${res.copied_files} attached file(s) copied).`);
          onArchived(await api(`/api/agendas/${agenda.id}`));
        } catch (error) {
          setErr(error);
        } finally {
          setBusy(false);
        }
      }}
    >
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-record-category-${item.id}`}>Record Category</label>
          <select id={`agendaitemforms-record-category-${item.id}`} value={category} onChange={(e) => setCategory(e.target.value)}>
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
          <input id={`agendaitemforms-document-number-${item.id}`} placeholder="e.g. RES-2026-09 or CTR-2026-04" value={docNumber} onChange={(e) => setDocNumber(e.target.value)} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-counterparty-vendor-optional-${item.id}`}>Counterparty / Vendor (optional)</label>
          <input id={`agendaitemforms-counterparty-vendor-optional-${item.id}`} placeholder="e.g. Heartland Electric" value={counterparty} onChange={(e) => setCounterparty(e.target.value)} />
        </div>
      </div>
      <div className="row gap-below">
        <div className="field field-main">
          <label htmlFor={`agendaitemforms-record-title-${item.id}`}>Record Title (required)</label>
          <input id={`agendaitemforms-record-title-${item.id}`} required value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-effective-date-2-${item.id}`}>Effective Date</label>
          <input id={`agendaitemforms-effective-date-2-${item.id}`} type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
        </div>
        <div className="field field-sm">
          <label htmlFor={`agendaitemforms-expiration-date-optional-${item.id}`}>Expiration Date (optional)</label>
          <input id={`agendaitemforms-expiration-date-optional-${item.id}`} type="date" value={expirationDate} onChange={(e) => setExpirationDate(e.target.value)} />
        </div>
      </div>
      <div className="between">
        <label className="check-option">
          <input
            type="checkbox"
            checked={isPublic}
            disabled={!finalized}
            aria-describedby={finalized ? undefined : `agendaitemforms-publish-hint-${item.id}`}
            onChange={(e) => setIsPublic(e.target.checked)}
            className="fit-width"
          />
          <span>Publish to Public Records portal</span>
        </label>
        {!finalized && (
          <span id={`agendaitemforms-publish-hint-${item.id}`} className="muted fine-print">Items can be published once the agenda is finalized.</span>
        )}
        <BusyButton type="submit" className="btn sm primary" busy={busy}>
          {busy ? 'Archiving…' : 'Archive to Public Records'}
        </BusyButton>
      </div>
      {statusMsg && <div className="ok-msg">{statusMsg}</div>}
      <FormError error={err} fields={{ category: `agendaitemforms-record-category-${item.id}`, doc_number: `agendaitemforms-document-number-${item.id}`, title: `agendaitemforms-record-title-${item.id}`, counterparty: `agendaitemforms-counterparty-vendor-optional-${item.id}`, effective_date: `agendaitemforms-effective-date-2-${item.id}`, expiration_date: `agendaitemforms-expiration-date-optional-${item.id}` }} />
    </form>
  );
}

