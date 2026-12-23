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
import { api } from '../../core/api.js';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

export function InlineTextDocForm({ agendaId, itemId, onUploaded }) {
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  return (
    <form
      style={{ marginTop: '.5rem' }}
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
      <div className="field" style={{ marginBottom: '.5rem' }}>
        <label htmlFor={`textdoc-title-${itemId}`}>Document title (required)</label>
        <input id={`textdoc-title-${itemId}`} placeholder="Document title (e.g. Staff Report)" required value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field" style={{ marginBottom: '.5rem' }}>
        <label htmlFor={`textdoc-body-${itemId}`}>Document text content (required)</label>
        <textarea id={`textdoc-body-${itemId}`} rows={3} placeholder="Enter text content (will be converted to PDF in the packet)..." required value={body} onChange={(e) => setBody(e.target.value)} />
      </div>
      <BusyButton type="submit" className="btn sm" busy={busy}>Add Text Document</BusyButton>
      <FormError error={err} fields={{ title: `textdoc-title-${itemId}`, content: `textdoc-body-${itemId}` }} />
    </form>
  );
}

export function InlineTemplateDocForm({ agenda, item, onGenerated }) {
  const [templates, setTemplates] = useState([]);
  const [selectedTplId, setSelectedTplId] = useState('');
  const [loaded, setLoaded] = useState(false);
  const [docKind, setDocKind] = useState('resolution');
  const [docNumber, setDocNumber] = useState(item.ordinance_number || '');
  const [title, setTitle] = useState(item.title || '');
  const [effectiveDate, setEffectiveDate] = useState('');
  const [body, setBody] = useState('');
  const [busy, setBusy] = useState(false);
  const [tplMsg, setTplMsg] = useState('');
  const [err, setErr] = useState('');
  const { askConfirm, confirmDialog } = useConfirmDialog();

  async function ensureTemplates() {
    if (loaded) return;
    setLoaded(true);
    try {
      const list = await api('/api/agendas/doc-templates');
      setTemplates(list || []);
      if (list?.length && !body) {
        const first = list[0];
        setSelectedTplId(String(first.id));
        setDocKind(first.doc_kind || 'resolution');
        setBody(first.body_template || '');
      }
    } catch (error) {
      setLoaded(false);
      setErr(error);
    }
  }

  async function handleSaveAsNewTemplate() {
    const name = await askConfirm({
      title: 'Save as New Template',
      promptLabel: 'New template name',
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
      });
      setTemplates((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      setTplMsg(`Updated template "${updated.name}".`);
    } catch (error) {
      setErr(error);
    }
  }

  return (
    <>
    <form
      style={{ marginTop: '.5rem', padding: '.6rem', background: 'var(--cd-slate-50)', borderRadius: 6, border: '1px solid var(--cd-slate-300)' }}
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
      <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`tpl-sel-${item.id}`}>Template</label>
          <select
            id={`tpl-sel-${item.id}`}
            value={selectedTplId}
            onClick={ensureTemplates}
            onChange={(e) => {
              setSelectedTplId(e.target.value);
              const tpl = templates.find((t) => String(t.id) === e.target.value);
              if (tpl) {
                setDocKind(tpl.doc_kind || 'resolution');
                setBody(tpl.body_template || '');
              }
            }}
          >
            <option value="">-- Choose template --</option>
            {templates.map((t) => (
              <option key={t.id} value={t.id}>{t.name} ({t.doc_kind})</option>
            ))}
          </select>
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`tpl-num-${item.id}`}>Document Number</label>
          <input id={`tpl-num-${item.id}`} placeholder="e.g. ORD-2026-04 or RES-2026-12" value={docNumber} onChange={(e) => setDocNumber(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`tpl-date-${item.id}`}>Effective Date (optional)</label>
          <input id={`tpl-date-${item.id}`} type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
        </div>
      </div>
      <div className="field" style={{ marginBottom: '.5rem' }}>
        <label htmlFor={`tpl-title-${item.id}`}>Document Title (required)</label>
        <input id={`tpl-title-${item.id}`} required value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="field" style={{ marginBottom: '.5rem' }}>
        <label htmlFor={`tpl-body-${item.id}`}>Body (supports {'{{city_name}}'}, {'{{doc_number}}'}, {'{{title}}'}, {'{{meeting_date}}'}, {'{{effective_date}}'}) (required)</label>
        <textarea id={`tpl-body-${item.id}`} rows={7} required value={body} onChange={(e) => setBody(e.target.value)} />
      </div>
      <div className="actions" style={{ flexWrap: 'wrap', gap: '.4rem' }}>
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
      {tplMsg && <div role="status" className="ok-msg" style={{ marginTop: '.4rem' }}>{tplMsg}</div>}
      <FormError error={err} fields={{ doc_kind: `tpl-sel-${item.id}`, doc_number: `tpl-num-${item.id}`, title: `tpl-title-${item.id}`, body: `tpl-body-${item.id}`, body_template: `tpl-body-${item.id}`, effective_date: `tpl-date-${item.id}` }} />
    </form>
    {confirmDialog}
    </>
  );
}

export function AdoptToCodeForm({ agenda, item, onCodified }) {
  const [chapters, setChapters] = useState([]);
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
  const [err, setErr] = useState('');

  async function ensureChapters() {
    if (loaded) return;
    setLoaded(true);
    try {
      const res = await api('/api/codification/admin');
      const list = res?.chapters || [];
      setChapters(list);
      if (list.length && !chapterId) setChapterId(String(list[0].id));
    } catch (error) {
      setLoaded(false);
      setErr(error);
    }
  }

  return (
    <form
      style={{ marginTop: '.5rem', padding: '.6rem', background: 'var(--cd-green-50)', borderRadius: 6, border: '1px solid var(--cd-green-200)' }}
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
      <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-code-chapter-${item.id}`}>Code Chapter (required)</label>
          <select id={`agendaitemforms-code-chapter-${item.id}`} required value={chapterId} onClick={ensureChapters} onChange={(e) => setChapterId(e.target.value)}>
            <option value="">-- Select chapter --</option>
            {chapters.map((c) => (
              <option key={c.id} value={c.id}>{c.code_prefix} — {c.title}</option>
            ))}
          </select>
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-section-number-${item.id}`}>Section Number (required)</label>
          <input id={`agendaitemforms-section-number-${item.id}`} required placeholder="e.g. 301.05" value={sectionNumber} onChange={(e) => setSectionNumber(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-ordinance-number-${item.id}`}>Ordinance Number (required)</label>
          <input id={`agendaitemforms-ordinance-number-${item.id}`} required placeholder="e.g. ORD-2026-04" value={ordinanceNumber} onChange={(e) => setOrdinanceNumber(e.target.value)} />
        </div>
      </div>
      <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
        <div className="field" style={{ flex: 2 }}>
          <label htmlFor={`agendaitemforms-code-section-title-${item.id}`}>Code Section Title</label>
          <input id={`agendaitemforms-code-section-title-${item.id}`} value={sectionTitle} onChange={(e) => setSectionTitle(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-effective-date-${item.id}`}>Effective Date</label>
          <input id={`agendaitemforms-effective-date-${item.id}`} type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
        </div>
      </div>
      <div className="field" style={{ marginBottom: '.5rem' }}>
        <label htmlFor={`agendaitemforms-adopted-code-text-${item.id}`}>Adopted Code Text</label>
        <textarea aria-describedby={`agendaitemforms-adopted-hint-${item.id}`} id={`agendaitemforms-adopted-code-text-${item.id}`} rows={4} value={body} onChange={(e) => setBody(e.target.value)} />
        <span id={`agendaitemforms-adopted-hint-${item.id}`} className="muted" style={{ fontSize: '.8rem' }}>Required for a new section. Leave blank to keep the text of an existing section.</span>
      </div>
      <BusyButton type="submit" className="btn sm primary" busy={busy}>Adopt &amp; Tag City Code</BusyButton>
      {statusMsg && <div role="status" className="ok-msg" style={{ marginTop: '.4rem' }}>{statusMsg}</div>}
      <FormError error={err} fields={{ chapter_id: `agendaitemforms-code-chapter-${item.id}`, section_number: `agendaitemforms-section-number-${item.id}`, ordinance_number: `agendaitemforms-ordinance-number-${item.id}`, section_title: `agendaitemforms-code-section-title-${item.id}`, effective_date: `agendaitemforms-effective-date-${item.id}`, body: `agendaitemforms-adopted-code-text-${item.id}` }} />
    </form>
  );
}

export function ArchiveToRecordsForm({ agenda, item, onArchived }) {
  const [category, setCategory] = useState('Resolution');
  const [docNumber, setDocNumber] = useState(item.ordinance_number || '');
  const [title, setTitle] = useState(item.title || '');
  const [counterparty, setCounterparty] = useState('');
  const [effectiveDate, setEffectiveDate] = useState(agenda.meeting_date || '');
  const [expirationDate, setExpirationDate] = useState('');
  const finalized = Boolean(agenda.finalized_at) || String(agenda.status || '').toLowerCase().startsWith('finalized');
  const [publishChoice, setIsPublic] = useState(true);
  const isPublic = finalized && publishChoice;
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [err, setErr] = useState('');

  return (
    <form
      style={{ marginTop: '.5rem', padding: '.6rem', background: 'var(--cd-blue-50)', borderRadius: 6, border: '1px solid var(--cd-blue-200)' }}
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
      <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
        <div className="field" style={{ flex: 1 }}>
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
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-document-number-${item.id}`}>Document Number</label>
          <input id={`agendaitemforms-document-number-${item.id}`} placeholder="e.g. RES-2026-09 or CTR-2026-04" value={docNumber} onChange={(e) => setDocNumber(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-counterparty-vendor-optional-${item.id}`}>Counterparty / Vendor (optional)</label>
          <input id={`agendaitemforms-counterparty-vendor-optional-${item.id}`} placeholder="e.g. Heartland Electric" value={counterparty} onChange={(e) => setCounterparty(e.target.value)} />
        </div>
      </div>
      <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
        <div className="field" style={{ flex: 2 }}>
          <label htmlFor={`agendaitemforms-record-title-${item.id}`}>Record Title (required)</label>
          <input id={`agendaitemforms-record-title-${item.id}`} required value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-effective-date-2-${item.id}`}>Effective Date</label>
          <input id={`agendaitemforms-effective-date-2-${item.id}`} type="date" value={effectiveDate} onChange={(e) => setEffectiveDate(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor={`agendaitemforms-expiration-date-optional-${item.id}`}>Expiration Date (optional)</label>
          <input id={`agendaitemforms-expiration-date-optional-${item.id}`} type="date" value={expirationDate} onChange={(e) => setExpirationDate(e.target.value)} />
        </div>
      </div>
      <div className="row" style={{ justifyContent: 'space-between', alignItems: 'center', gap: '.5rem' }}>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontSize: '.85rem', cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={isPublic}
            disabled={!finalized}
            aria-describedby={finalized ? undefined : `agendaitemforms-publish-hint-${item.id}`}
            onChange={(e) => setIsPublic(e.target.checked)}
            style={{ width: 'auto' }}
          />
          <span>Publish to Public Records portal</span>
        </label>
        {!finalized && (
          <span id={`agendaitemforms-publish-hint-${item.id}`} className="muted" style={{ fontSize: '.8rem' }}>Items can be published once the agenda is finalized.</span>
        )}
        <BusyButton type="submit" className="btn sm primary" busy={busy}>
          {busy ? 'Archiving…' : 'Archive to Public Records'}
        </BusyButton>
      </div>
      {statusMsg && <div role="status" className="ok-msg" style={{ marginTop: '.4rem' }}>{statusMsg}</div>}
      <FormError error={err} fields={{ category: `agendaitemforms-record-category-${item.id}`, doc_number: `agendaitemforms-document-number-${item.id}`, title: `agendaitemforms-record-title-${item.id}`, counterparty: `agendaitemforms-counterparty-vendor-optional-${item.id}`, effective_date: `agendaitemforms-effective-date-2-${item.id}`, expiration_date: `agendaitemforms-expiration-date-optional-${item.id}` }} />
    </form>
  );
}

