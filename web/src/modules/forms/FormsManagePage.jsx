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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api, formatDate } from '../../core/api.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { changedFields } from '../../core/formFields.js';
import { scrollBehavior, handleTabListKeyDown } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { announce } from '../../core/announce.js';
import { onLocationChange } from '../../core/router.js';
import RowActions from '../../core/RowActions.jsx';

const FORM_TABS = ['list', 'create', 'notifications'];

const EMPTY_FORM = {
  title: '',
  form_kind: 'form',
  description: '',
  allow_anonymous: true,
  show_poll_results: true,
  closes_at: '',
  is_public: true,
  sort_order: 0,
  forward_emails: '',
  fields: [],
};

const FORM_NOTIFICATION_EVENTS = [
  {
    key: 'forms_submitted',
    label: 'New Custom Form or Poll Submission',
    description: 'Sent to configured staff recipients whenever a resident submits a standalone form or poll.',
  },
];

function formToDraft(frm) {
  return {
    title: frm.title || '',
    form_kind: frm.form_kind || 'form',
    description: frm.description || '',
    allow_anonymous: Boolean(frm.allow_anonymous),
    show_poll_results: Boolean(frm.show_poll_results),
    closes_at: frm.closes_at || '',
    is_public: Boolean(frm.is_public),
    sort_order: frm.sort_order || 0,
    forward_emails: frm.forward_emails || '',
    fields: Array.isArray(frm.fields) ? frm.fields : [],
  };
}

function draftPayload(draft) {
  return {
    ...draft,
    title: draft.title.trim(),
    description: draft.description.trim(),
    closes_at: draft.closes_at || null,
    sort_order: Number(draft.sort_order) || 0,
    forward_emails: (draft.forward_emails || '').trim(),
  };
}

export default function FormsManagePage({ initialTab = '', initialFormId = null, initialView = '' }) {
  const keepRef = useKeepFocus();
  const [forms, setForms] = useState([]);
  const [formsError, setFormsError] = useState('');
  const [editingId, setEditingId] = useState(null);
  const [saveError, setSaveError] = useState(null);
  useEffect(() => { setSaveError(null); }, [editingId]);
  const [editingForm, setEditingForm] = useState(null);
  const [tab, setTab] = useUrlTab('forms-manage', FORM_TABS, 'list', initialTab);
  const editHeadingRef = useViewFocus(tab === 'create' ? editingId || 'new' : null);
  const [formDraft, setFormDraft] = useState({ ...EMPTY_FORM });

  // New/Edit field builder inputs
  const [editingFieldIdx, setEditingFieldIdx] = useState(null);
  const [fSection, setFSection] = useState('Form Details');
  const [fLabel, setFLabel] = useState('');
  const [fType, setFType] = useState('text');
  const [fOptionList, setFOptionList] = useState(['', '']);
  const [fReq, setFReq] = useState(false);

  const resetFieldBuilder = useCallback(() => {
    setEditingFieldIdx(null);
    setFSection('Form Details');
    setFLabel('');
    setFType('text');
    setFOptionList(['', '']);
    setFReq(false);
  }, []);

  // Submissions viewer
  const [selectedForm, setSelectedForm] = useState(null);
  const responsesHeadingRef = useViewFocus(selectedForm?.id);
  const [submissions, setSubmissions] = useState([]);
  const [subsLoading, setSubsLoading] = useState(false);
  const [subsError, setSubsError] = useState('');
  const subPg = usePagination(submissions, 25);
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const loadForms = useCallback(async () => {
    try {
      const rows = await api('/api/forms');
      setForms(Array.isArray(rows) ? rows : []);
      setFormsError('');
    } catch (err) {
      setFormsError(err.message);
    }
  }, []);

  useEffect(() => { loadForms(); }, [loadForms]);

  const populateEditDraft = useCallback((frm) => {
    setEditingId(frm.id);
    setEditingForm(frm);
    setFormDraft(formToDraft(frm));
    resetFieldBuilder();
  }, [resetFieldBuilder]);

  // The address already acted on, so that reloading the list does not open a form again.
  const openedRef = useRef('');
  const subsSeqRef = useRef(0);

  const loadSubmissions = useCallback(async (frm, pushUrl = true) => {
    const seq = ++subsSeqRef.current;
    setSelectedForm(frm);
    // Never leave another form's responses under this title.
    setSubmissions([]);
    setSubsError('');
    setSubsLoading(true);
    if (pushUrl && typeof location !== 'undefined') {
      const target = `/app/forms-manage/${frm.id}/submissions`;
      openedRef.current = `${frm.id}/submissions`;
      if (location.pathname !== target) pushAppUrl(target);
    }
    try {
      const rows = await fetchAllPages(`/api/forms/${frm.id}/submissions`);
      if (seq === subsSeqRef.current) setSubmissions(rows);
    } catch (err) {
      if (seq === subsSeqRef.current) setSubsError(err.message);
    } finally {
      if (seq === subsSeqRef.current) setSubsLoading(false);
    }
  }, []);

  const updateSubmission = async (id, change) => {
    await api(`/api/forms/submissions/${id}`, { method: 'PATCH', body: JSON.stringify(change) });
    setSubmissions((prev) => prev.map((row) => (row.id === id ? { ...row, ...change } : row)));
  };

  const syncFromUrl = useCallback(() => {
    if (typeof location === 'undefined' || forms.length === 0) return;
    let key = '';
    if (/^\/app\/forms-manage(\/|$)/.test(location.pathname)) {
      key = location.pathname.match(/^\/app\/forms-manage\/(\d+(?:\/submissions)?)$/)?.[1] || '';
    } else if (initialFormId) {
      key = initialView === 'submissions' ? `${initialFormId}/submissions` : String(initialFormId);
    }
    if (openedRef.current === key) return;
    if (!key) {
      if (openedRef.current.endsWith('/submissions')) setSelectedForm(null);
      openedRef.current = '';
      return;
    }
    const frm = forms.find((f) => f.id === parseInt(key, 10));
    if (!frm) return;
    openedRef.current = key;
    if (key.endsWith('/submissions')) {
      loadSubmissions(frm, false);
    } else {
      // Coming back to the form that is still open must not discard unsaved typing.
      if (editingId !== frm.id) populateEditDraft(frm);
      setTab('create', { skipUrl: true });
    }
  }, [editingId, forms, initialFormId, initialView, loadSubmissions, populateEditDraft, setTab]);

  useEffect(() => {
    syncFromUrl();
  }, [syncFromUrl]);

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    return onLocationChange(() => syncFromUrl());
  }, [syncFromUrl]);

  const buildDraftField = (existing = null, index = 0) => {
    const key = existing?.key
      || fLabel.trim().toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '').slice(0, 40)
      || `field_${index + 1}`;
    const fld = {
      ...(existing || {}),
      key,
      section: fSection.trim() || 'Form Details',
      label: fLabel.trim(),
      type: fType,
      required: fReq,
    };
    if (fType === 'select' || fType === 'radio') {
      fld.options = fOptionList.map((s) => s.trim()).filter(Boolean);
    } else {
      delete fld.options;
    }
    return fld;
  };

  const commitDraftField = () => {
    if (!fLabel.trim()) return;
    setFormDraft((d) => {
      const current = Array.isArray(d.fields) ? d.fields : [];
      if (editingFieldIdx !== null && editingFieldIdx >= 0 && editingFieldIdx < current.length) {
        const updated = current.map((item, idx) => (idx === editingFieldIdx ? buildDraftField(item, idx) : item));
        return { ...d, fields: updated };
      }
      return { ...d, fields: [...current, buildDraftField(null, current.length)] };
    });
    setEditingFieldIdx(null);
    setFLabel('');
    setFOptionList(['', '']);
    setFReq(false);
  };

  const startEditField = (fld, idx) => {
    setEditingFieldIdx(idx);
    setFSection(fld.section || 'Form Details');
    setFLabel(fld.label || '');
    setFType(fld.type || 'text');
    const existingOpts = Array.isArray(fld.options) ? fld.options.filter(Boolean) : [];
    setFOptionList(existingOpts.length >= 2 ? existingOpts : [...existingOpts, ...Array(2 - existingOpts.length).fill('')]);
    setFReq(Boolean(fld.required));
  };

  const removeField = (idx) => {
    if (editingFieldIdx === idx) resetFieldBuilder();
    // The question being edited moves up when an earlier one is removed.
    else if (editingFieldIdx !== null && idx < editingFieldIdx) setEditingFieldIdx(editingFieldIdx - 1);
    setFormDraft((d) => ({ ...d, fields: d.fields.filter((_, i) => i !== idx) }));
    announce('Question removed');
  };

  const closeEditor = () => {
    setEditingId(null);
    setEditingForm(null);
    setFormDraft({ ...EMPTY_FORM });
    resetFieldBuilder();
    setTab('list');
  };

  const saveForm = async (e) => {
    e.preventDefault();
    setSaveError(null);
    if (busy) return;
    if (!formDraft.title.trim()) return;
    const hasPendingOptions = fOptionList.some((s) => s.trim().length > 0);
    if (!fLabel.trim() && (fType === 'select' || fType === 'radio') && hasPendingOptions) {
      setSaveError('Please enter a Question / Field Label for your options before saving.');
      return;
    }
    let nextFields = Array.isArray(formDraft.fields) ? [...formDraft.fields] : [];
    if (fLabel.trim()) {
      if (editingFieldIdx !== null && editingFieldIdx >= 0 && editingFieldIdx < nextFields.length) {
        nextFields[editingFieldIdx] = buildDraftField(nextFields[editingFieldIdx], editingFieldIdx);
      } else {
        nextFields.push(buildDraftField(null, nextFields.length));
      }
    }
    setBusy(true);
    try {
      const payload = draftPayload({ ...formDraft, fields: nextFields });
      if (editingId) {
        const changes = changedFields(payload, draftPayload(formToDraft(editingForm)));
        await api(`/api/forms/${editingId}`, { method: 'PATCH', body: JSON.stringify(changes) });
        showToast('Form updated', 'ok');
      } else {
        await api('/api/forms', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Form created', 'ok');
      }
      closeEditor();
      await loadForms();
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  };

  /** A blank builder, leaving any form that was being edited. */
  const openNewForm = () => {
    if (editingId) {
      setEditingId(null);
      setEditingForm(null);
      setFormDraft({ ...EMPTY_FORM });
      resetFieldBuilder();
    }
    setSelectedForm(null);
    setTab('create');
  };

  usePageTitle(selectedForm ? `Responses: ${selectedForm.title}` : editingForm && tab === 'create' ? `Editing: ${editingForm.title}` : { list: 'Forms', create: 'Form Builder', notifications: 'Notifications' }[tab]);

  return (
    <section ref={keepRef} id="section-forms-manage">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>Forms &amp; Opinion Polls</h1>
        <div className="actions">
          {tab !== 'create' && (
            <button type="button" className="btn primary" onClick={openNewForm}>
              + Create Form / Poll
            </button>
          )}
          <a href="/forms" target="_blank" rel="noreferrer" className="btn sm">View Public Forms &amp; Polls<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Forms management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab !== 'notifications'} tabIndex={tab !== 'notifications' ? 0 : -1} type="button" className={`btn sm${tab !== 'notifications' ? ' active' : ''}`} onClick={() => { setSelectedForm(null); setTab('list'); }}>
          Forms &amp; Polls ({forms.length})
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>

      {tab === 'create' && (
      <div className="card">
        <h2 ref={editHeadingRef} tabIndex={-1}>{editingId ? 'Edit Form / Poll' : 'Create New Form or Opinion Poll'}</h2>
        <form onSubmit={saveForm}>
          <FormError error={saveError} fields={{ title: 'frm-title', form_kind: 'frm-kind', closes_at: 'frm-closes', description: 'frm-desc', forward_emails: 'frm-forward' }} />
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 2, minWidth: 220 }}>
              <label htmlFor="frm-title">Title (required)</label>
              <input id="frm-title" required value={formDraft.title} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, title: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 150 }}>
              <label htmlFor="frm-kind">Type</label>
              <select id="frm-kind" value={formDraft.form_kind} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, form_kind: value })); }}>
                <option value="form">Custom Form / Application</option>
                <option value="poll">Community Opinion Poll</option>
              </select>
            </div>
            <div className="field" style={{ minWidth: 150 }}>
              <label htmlFor="frm-closes">Closes After Date</label>
              <input id="frm-closes" type="date" value={formDraft.closes_at || ''} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, closes_at: value })); }} />
            </div>
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="frm-desc">Description / Instructions</label>
            <input id="frm-desc" value={formDraft.description} onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, description: value })); }} />
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="frm-forward">Forward Submissions To (optional, comma-separated email addresses)</label>
            <input
              id="frm-forward"
              placeholder="e.g. planner@city.gov, engineer@city.gov"
              value={formDraft.forward_emails || ''}
              onChange={(e) => { const { value } = e.target; setFormDraft((d) => ({ ...d, forward_emails: value })); }}
            />
          </div>

          <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={formDraft.is_public} onChange={(e) => { const { checked } = e.target; setFormDraft((d) => ({ ...d, is_public: checked })); }} />
              <span>Published on Public Portal</span>
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={formDraft.allow_anonymous} onChange={(e) => { const { checked } = e.target; setFormDraft((d) => ({ ...d, allow_anonymous: checked })); }} />
              <span>{formDraft.form_kind === 'poll' ? 'Informal poll: anyone can vote without signing in, and may vote more than once' : 'Allow anonymous submissions'}</span>
            </label>
            {formDraft.form_kind === 'poll' && (
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={formDraft.show_poll_results} onChange={(e) => { const { checked } = e.target; setFormDraft((d) => ({ ...d, show_poll_results: checked })); }} />
                <span>Show live poll results to residents</span>
              </label>
            )}
          </div>

          <div style={{ padding: '.75rem', background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, marginBottom: '.85rem' }}>
            <strong style={{ fontSize: '.9rem' }}>Form Questions ({(formDraft.fields || []).length})</strong>
            {(formDraft.fields || []).length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '.3rem', margin: '.5rem 0 .7rem' }}>
                {formDraft.fields.map((f, idx) => (
                  <div key={`${f.key}-${idx}`} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: 'var(--cd-white)', border: '1px solid var(--cd-slate-200)', borderRadius: 4, padding: '4px 8px', fontSize: '.84rem' }}>
                    <div>
                      {f.section && <span className="muted">[{f.section}] </span>}
                      <strong id={`frm-question-${idx}`}>{f.label}</strong>{' '}
                      <span className="muted">({f.type}{f.required ? ', required' : ''})</span>
                      {Array.isArray(f.options) && f.options.length > 0 && (
                        <div className="muted" style={{ fontSize: '.78rem' }}>Options: {f.options.join(' · ')}</div>
                      )}
                    </div>
                    <div className="actions" style={{ gap: '.35rem' }}>
                      <button aria-label={`Edit field: ${f.label}`} type="button" className="btn sm" aria-describedby={`frm-question-${idx}`} onClick={() => startEditField(f, idx)}>
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Remove question ${f.label || idx + 1}`}
                        onClick={() => removeField(idx)}
                      >
                        &times;
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '.45rem', marginTop: '.45rem' }}>
              <label className="labelled-field">
                <span>Section</span>
                <input aria-label="Section name" placeholder="Section (e.g. Application Details)" value={fSection} onChange={(e) => setFSection(e.target.value)} />
              </label>
              <select aria-label="Field format" value={fType} onChange={(e) => setFType(e.target.value)}>
                <option value="text">Short Text</option>
                <option value="textarea">Long Text</option>
                <option value="radio">Single Choice / Poll Options (Radio)</option>
                <option value="select">Dropdown List (Select)</option>
                <option value="yes_no_explain">Yes / No + Explain</option>
                <option value="number">Number</option>
                <option value="date">Date</option>
              </select>
              <label className="labelled-field">
                <span>Question / Field Label</span>
                <input aria-label="Question / Field Label"
                  placeholder="Question / Field Label"
                  value={fLabel}
                  onChange={(e) => setFLabel(e.target.value)}
                  style={{ gridColumn: '1 / -1' }}
                />
              </label>
              {(fType === 'select' || fType === 'radio') && (
                <div style={{ gridColumn: '1 / -1', display: 'grid', gap: '.4rem' }}>
                  <div className="muted" style={{ fontSize: '.82rem', fontWeight: 600 }}>Answer Options</div>
                  {fOptionList.map((opt, optIdx) => (
                    <div key={optIdx} style={{ display: 'flex', gap: '.4rem', alignItems: 'center' }}>
                      <label className="labelled-field">
                        <span>Option</span>
                        <input
                          type="text"
                          aria-label={`Option ${optIdx + 1}`}
                          placeholder={`Option ${optIdx + 1}`}
                          value={opt}
                          onChange={(e) => {
                            const val = e.target.value;
                            setFOptionList((prev) => prev.map((item, i) => (i === optIdx ? val : item)));
                          }}
                        />
                      </label>
                      {fOptionList.length > 1 && (
                        <button
                          type="button"
                          className="btn sm"
                          aria-label={`Remove Option ${optIdx + 1}`}
                          onClick={() => setFOptionList((prev) => prev.filter((_, i) => i !== optIdx))}
                        >
                          Remove
                        </button>
                      )}
                    </div>
                  ))}
                  <div>
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => setFOptionList((prev) => [...prev, ''])}
                    >
                      + Add Option
                    </button>
                  </div>
                </div>
              )}
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.84rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={fReq} onChange={(e) => setFReq(e.target.checked)} />
                Required
              </label>
              <div style={{ textAlign: 'right', display: 'flex', justifyContent: 'flex-end', gap: '.4rem' }}>
                {editingFieldIdx !== null && (
                  <button type="button" className="btn sm" onClick={resetFieldBuilder}>Cancel Edit</button>
                )}
                <button type="button" className="btn sm" onClick={commitDraftField}>
                  {editingFieldIdx !== null ? 'Update Question' : '+ Add Question'}
                </button>
              </div>
            </div>
          </div>

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? 'Saving…' : (editingId ? 'Save Form' : 'Create Form')}
            </BusyButton>
            <button type="button" className="btn" onClick={closeEditor}>
              Cancel
            </button>
          </div>
        </form>
      </div>
      )}

      {tab === 'list' && (
      <>
      <div className="card">
        <h2>Configured Forms &amp; Polls ({forms.length})</h2>
        {formsError && (
          <div role="alert" className="error-msg">
            Forms could not be loaded: {formsError}{' '}
            <button type="button" className="btn sm" onClick={loadForms}>Try Again</button>
          </div>
        )}
        <div role="region" tabIndex={0} aria-label="Configured Forms & Polls" style={{ overflowX: 'auto' }}>
        <DataTable aria-label="Configured Forms & Polls">
          <thead>
            <tr><th scope="col">Title</th><th scope="col">Type</th><th scope="col">Submissions</th><th scope="col">Status</th><th scope="col" style={{ width: 240 }}>Actions</th></tr>
          </thead>
          <tbody>
            {forms.map((frm) => (
              <tr key={frm.id}>
                <td>
                  <strong>{frm.title}</strong>
                  {frm.description && <div className="muted" style={{ fontSize: '.82rem' }}>{frm.description}</div>}
                </td>
                <td><span className="badge neutral">{frm.form_kind === 'poll' ? 'Opinion Poll' : 'Form'}</span></td>
                <td>{frm.submission_count || 0}</td>
                <td><span className={`badge ${frm.is_public ? 'active' : 'disabled'}`}>{frm.is_public ? 'Public' : 'Hidden'}</span></td>
                <td>
                  <RowActions label={`More actions for form ${frm.title}`}>
                    <button type="button" className="btn sm primary" aria-label={`Responses for ${frm.title}`} onClick={() => loadSubmissions(frm)}>Responses</button>
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`Edit form ${frm.title}`}
                      onClick={() => {
                        populateEditDraft(frm);
                        setTab('create', { skipUrl: true });
                        const target = `/app/forms-manage/${frm.id}`;
                        openedRef.current = String(frm.id);
                        if (location.pathname !== target) pushAppUrl(target);
                        window.scrollTo({ top: 0, behavior: scrollBehavior() });
                      }}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Delete form ${frm.title}`}
                      onClick={async () => {
                        if (!(await confirmAction(`Delete "${frm.title}" and all its submissions?`))) return;
                        await api(`/api/forms/${frm.id}`, { method: 'DELETE' });
                        if (selectedForm?.id === frm.id) setSelectedForm(null);
                        await loadForms();
                      }}
                    >
                      Delete
                    </button>
                  </RowActions>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      </div>

      {selectedForm && (
        <div className="card">
          <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 ref={responsesHeadingRef} tabIndex={-1} style={{ margin: 0 }}>Responses: {selectedForm.title} ({submissions.length})</h2>
            <div className="actions">
              <a className="btn sm" href={`/api/forms/${selectedForm.id}/submissions.csv`} target="_blank" rel="noreferrer">Export CSV<span className="sr-only"> (opens in new tab)</span></a>
              <button
                type="button"
                className="btn sm"
                onClick={() => {
                  setSelectedForm(null);
                  if (location.pathname !== '/app/forms-manage') pushAppUrl('/app/forms-manage');
                }}
              >
                Close
              </button>
            </div>
          </div>
          {subsError ? (
            <div role="alert" className="error-msg">
              Responses could not be loaded: {subsError}{' '}
              <button type="button" className="btn sm" onClick={() => loadSubmissions(selectedForm, false)}>Try Again</button>
            </div>
          ) : subsLoading ? (
            <LoadingSkeleton variant="table" label="Loading responses…" />
          ) : submissions.length === 0 ? (
            <EmptyState>No submissions yet.</EmptyState>
          ) : (
            <>
            <p id="forms-autosave-hint" className="muted">A response's status saves as soon as you change it.</p>
            <div role="region" tabIndex={0} aria-label={`Responses for ${selectedForm.title}`} style={{ overflowX: 'auto' }}>
            <DataTable aria-label={`Responses for ${selectedForm.title}`}>
              <thead>
                <tr><th scope="col">Submitted</th><th scope="col">Submitter</th><th scope="col">Responses</th><th scope="col">Status</th></tr>
              </thead>
              <tbody>
                {subPg.pageItems.map((s) => (
                  <tr key={s.id}>
                    <td className="muted" style={{ fontSize: '.82rem' }}>{formatDate(s.created_at)}</td>
                    <td style={{ fontSize: '.85rem' }}>
                      <strong>{s.submitter_name || 'Anonymous'}</strong>
                      {s.submitter_email && <div className="muted">{s.submitter_email}</div>}
                    </td>
                    <td style={{ fontSize: '.84rem' }}>
                      {Object.entries(s.responses || {}).map(([k, v]) => (
                        <div key={k}>
                          <strong>{(selectedForm.fields || []).find((f) => f.key === k)?.label || k.replace(/_/g, ' ')}:</strong>{' '}
                          {typeof v === 'object' && v !== null ? `${v.answer || ''} — ${v.explanation || ''}` : String(v || '—')}
                        </div>
                      ))}
                    </td>
                    <td>
                      <select aria-label={`Status of response #${s.id}`}
                        aria-describedby="forms-autosave-hint"
                        value={s.status}
                        style={{ width: 'auto', fontSize: '.82rem', padding: '2px 6px' }}
                        onChange={(e) => updateSubmission(s.id, { status: e.target.value })}
                      >
                        <option value="new">New</option>
                        <option value="reviewed">Reviewed</option>
                        <option value="archived">Archived</option>
                      </select>
                      <a
                        className="btn sm"
                        href={`/api/forms/submissions/${s.id}/pdf`}
                        target="_blank"
                        rel="noreferrer"
                        style={{ marginLeft: '.4rem' }}
                      >
                        PDF
                      <span className="sr-only"> (opens in new tab)</span></a>
                      <div style={{ marginTop: '.35rem' }}>
                        <label className="labelled-field">
                          <span>Staff notes</span>
                          <input aria-label={`Staff notes for response #${s.id}`}
                            style={{ fontSize: '.78rem', padding: '3px 6px', width: 170 }}
                            placeholder="Staff notes…"
                            defaultValue={s.staff_notes || ''}
                            onBlur={async (e) => {
                              const val = e.target.value;
                              if (val === (s.staff_notes || '')) return;
                              await updateSubmission(s.id, { staff_notes: val });
                            }}
                          />
                        </label>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
            <Pagination
              page={subPg.page}
              totalPages={subPg.totalPages}
              totalItems={subPg.totalItems}
              pageSize={subPg.pageSize}
              onPageChange={subPg.setPage}
              onPageSizeChange={subPg.setPageSize}
            />
            </>
          )}
        </div>
      )}
      </>
      )}

      {tab === 'notifications' && (
      <ModuleNotificationsCard
        moduleId="forms"
        title="Forms & Polls Email Notifications"
        events={FORM_NOTIFICATION_EVENTS}
      />
      )}
    </section>
  );
}
