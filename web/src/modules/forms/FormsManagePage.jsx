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

import React, { useCallback, useEffect, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api, formatDate } from '../../core/api.js';
import { scrollBehavior, handleTabListKeyDown } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';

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

export default function FormsManagePage({ initialTab = '', initialFormId = null, initialView = '' }) {
  const [forms, setForms] = useState([]);
  const [editingId, setEditingId] = useState(null);
  const [tab, setTab] = useUrlTab('forms-manage', FORM_TABS, 'list', initialTab);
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
  const [submissions, setSubmissions] = useState([]);
  const subPg = usePagination(submissions, 25);
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const loadForms = useCallback(async () => {
    const rows = await api('/api/forms');
    setForms(Array.isArray(rows) ? rows : []);
  }, []);

  useEffect(() => {
    loadForms().catch((e) => showToast(e.message, 'error'));
  }, [loadForms, showToast]);

  const populateEditDraft = useCallback((frm) => {
    setEditingId(frm.id);
    setFormDraft({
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
    });
    resetFieldBuilder();
  }, [resetFieldBuilder]);

  const loadSubmissions = useCallback(async (frm, pushUrl = true) => {
    setSelectedForm(frm);
    if (pushUrl && typeof history !== 'undefined' && typeof location !== 'undefined') {
      const target = `/app/forms-manage/${frm.id}/submissions`;
      if (location.pathname !== target) history.pushState(null, '', target);
    }
    try {
      const rows = await api(`/api/forms/${frm.id}/submissions`);
      setSubmissions(Array.isArray(rows) ? rows : []);
    } catch (err) {
      showToast(err.message, 'error');
    }
  }, [showToast]);

  const syncFromUrl = useCallback(() => {
    if (typeof location === 'undefined' || forms.length === 0) return;
    const subMatch = location.pathname.match(/^\/app\/forms-manage\/(\d+)\/submissions$/);
    const idMatch = location.pathname.match(/^\/app\/forms-manage\/(\d+)$/);
    const targetId = subMatch ? Number(subMatch[1]) : (idMatch ? Number(idMatch[1]) : initialFormId);
    const view = subMatch ? 'submissions' : initialView;
    if (!targetId) return;
    const frm = forms.find((f) => f.id === targetId);
    if (!frm) return;
    if (view === 'submissions') {
      loadSubmissions(frm, false);
    } else if (editingId !== frm.id) {
      populateEditDraft(frm);
      setTab('create', { skipUrl: true });
    }
  }, [editingId, forms, initialFormId, initialView, loadSubmissions, populateEditDraft, setTab]);

  useEffect(() => {
    syncFromUrl();
  }, [syncFromUrl]);

  useEffect(() => {
    if (typeof window === 'undefined') return undefined;
    const onPop = () => syncFromUrl();
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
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

  const saveForm = async (e) => {
    e.preventDefault();
    if (!formDraft.title.trim()) return;
    const hasPendingOptions = fOptionList.some((s) => s.trim().length > 0);
    if (!fLabel.trim() && (fType === 'select' || fType === 'radio') && hasPendingOptions) {
      showToast('Please enter a Question / Field Label for your options before saving.', 'error');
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
      const payload = {
        ...formDraft,
        fields: nextFields,
        title: formDraft.title.trim(),
        description: formDraft.description.trim(),
        closes_at: formDraft.closes_at || '',
        sort_order: Number(formDraft.sort_order) || 0,
        forward_emails: (formDraft.forward_emails || '').trim(),
      };
      if (editingId) {
        await api(`/api/forms/${editingId}`, { method: 'PATCH', body: JSON.stringify(payload) });
        showToast('Form updated', 'ok');
      } else {
        await api('/api/forms', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Form created', 'ok');
      }
      setEditingId(null);
      setFormDraft({ ...EMPTY_FORM });
      resetFieldBuilder();
      setTab('list');
      await loadForms();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section id="section-forms-manage">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>Forms &amp; Opinion Polls</h1>
        <a href="/forms" target="_blank" rel="noreferrer" className="btn sm">View Public Forms &amp; Polls<span className="sr-only"> (opens in new tab)</span></a>
      </div>

      <div className="tabs" role="tablist" aria-label="Forms management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'list'} tabIndex={tab === 'list' ? 0 : -1} type="button" className={`btn sm${tab === 'list' ? ' active' : ''}`} onClick={() => { setSelectedForm(null); setTab('list'); }}>
          Forms &amp; Polls ({forms.length})
        </button>
        <button role="tab" aria-selected={tab === 'create'} tabIndex={tab === 'create' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'create' ? ' active' : ''}`}
          onClick={() => {
            if (editingId) {
              setEditingId(null);
              setFormDraft({ ...EMPTY_FORM });
              resetFieldBuilder();
            }
            setTab('create');
          }}
        >
          {editingId ? 'Edit Form / Poll' : '+ Create Form / Poll'}
        </button>
        <button role="tab" aria-selected={tab === 'notifications'} tabIndex={tab === 'notifications' ? 0 : -1} type="button" className={`btn sm${tab === 'notifications' ? ' active' : ''}`} onClick={() => setTab('notifications')}>
          Email Notifications
        </button>
      </div>

      {tab === 'create' && (
      <div className="card">
        <h2>{editingId ? 'Edit Form / Poll' : 'Create New Form or Opinion Poll'}</h2>
        <form onSubmit={saveForm}>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 2, minWidth: 220 }}>
              <label htmlFor="frm-title">Title *</label>
              <input id="frm-title" required value={formDraft.title} onChange={(e) => setFormDraft((d) => ({ ...d, title: e.target.value }))} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 150 }}>
              <label htmlFor="frm-kind">Type</label>
              <select id="frm-kind" value={formDraft.form_kind} onChange={(e) => setFormDraft((d) => ({ ...d, form_kind: e.target.value }))}>
                <option value="form">Custom Form / Application</option>
                <option value="poll">Community Opinion Poll</option>
              </select>
            </div>
            <div className="field" style={{ minWidth: 150 }}>
              <label htmlFor="frm-closes">Closes After Date</label>
              <input id="frm-closes" type="date" value={formDraft.closes_at || ''} onChange={(e) => setFormDraft((d) => ({ ...d, closes_at: e.target.value }))} />
            </div>
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="frm-desc">Description / Instructions</label>
            <input id="frm-desc" value={formDraft.description} onChange={(e) => setFormDraft((d) => ({ ...d, description: e.target.value }))} />
          </div>

          <div className="field" style={{ marginBottom: '.75rem' }}>
            <label htmlFor="frm-forward">Forward Submissions To (optional, comma-separated email addresses)</label>
            <input
              id="frm-forward"
              placeholder="e.g. planner@city.gov, engineer@city.gov"
              value={formDraft.forward_emails || ''}
              onChange={(e) => setFormDraft((d) => ({ ...d, forward_emails: e.target.value }))}
            />
          </div>

          <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={formDraft.is_public} onChange={(e) => setFormDraft((d) => ({ ...d, is_public: e.target.checked }))} />
              <span>Published on Public Portal</span>
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
              <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={formDraft.allow_anonymous} onChange={(e) => setFormDraft((d) => ({ ...d, allow_anonymous: e.target.checked }))} />
              <span>Allow anonymous submissions</span>
            </label>
            {formDraft.form_kind === 'poll' && (
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                <input type="checkbox" style={{ width: 'auto', flexShrink: 0 }} checked={formDraft.show_poll_results} onChange={(e) => setFormDraft((d) => ({ ...d, show_poll_results: e.target.checked }))} />
                <span>Show live poll results to residents</span>
              </label>
            )}
          </div>

          <div style={{ padding: '.75rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, marginBottom: '.85rem' }}>
            <strong style={{ fontSize: '.9rem' }}>Form Questions ({(formDraft.fields || []).length})</strong>
            {(formDraft.fields || []).length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '.3rem', margin: '.5rem 0 .7rem' }}>
                {formDraft.fields.map((f, idx) => (
                  <div key={`${f.key}-${idx}`} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: '#fff', border: '1px solid #e2e8f0', borderRadius: 4, padding: '4px 8px', fontSize: '.84rem' }}>
                    <div>
                      {f.section && <span className="muted">[{f.section}] </span>}
                      <strong>{f.label}</strong>{' '}
                      <span className="muted">({f.type}{f.required ? ', required' : ''})</span>
                      {Array.isArray(f.options) && f.options.length > 0 && (
                        <div className="muted" style={{ fontSize: '.78rem' }}>Options: {f.options.join(' · ')}</div>
                      )}
                    </div>
                    <div className="actions" style={{ gap: '.35rem' }}>
                      <button type="button" className="btn sm" onClick={() => startEditField(f, idx)}>
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Remove question ${f.label || idx + 1}`}
                        onClick={() => {
                          if (editingFieldIdx === idx) resetFieldBuilder();
                          setFormDraft((d) => ({ ...d, fields: d.fields.filter((_, i) => i !== idx) }));
                        }}
                      >
                        &times;
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))', gap: '.45rem', marginTop: '.45rem' }}>
              <input aria-label="Section name" placeholder="Section (e.g. Application Details)" value={fSection} onChange={(e) => setFSection(e.target.value)} />
              <select aria-label="Field format" value={fType} onChange={(e) => setFType(e.target.value)}>
                <option value="text">Short Text</option>
                <option value="textarea">Long Text</option>
                <option value="radio">Single Choice / Poll Options (Radio)</option>
                <option value="select">Dropdown List (Select)</option>
                <option value="yes_no_explain">Yes / No + Explain</option>
                <option value="number">Number</option>
                <option value="date">Date</option>
              </select>
              <input aria-label="Question / Field Label"
                placeholder="Question / Field Label"
                value={fLabel}
                onChange={(e) => setFLabel(e.target.value)}
                style={{ gridColumn: '1 / -1' }}
              />
              {(fType === 'select' || fType === 'radio') && (
                <div style={{ gridColumn: '1 / -1', display: 'grid', gap: '.4rem' }}>
                  <div className="muted" style={{ fontSize: '.82rem', fontWeight: 600 }}>Answer Options</div>
                  {fOptionList.map((opt, optIdx) => (
                    <div key={optIdx} style={{ display: 'flex', gap: '.4rem', alignItems: 'center' }}>
                      <input
                        type="text"
                        aria-label={`Option ${optIdx + 1}`}
                        placeholder={`Option ${optIdx + 1}`}
                        value={opt}
                        onChange={(e) => {
                          const val = e.target.value;
                          setFOptionList((prev) => prev.map((item, i) => (i === optIdx ? val : item)));
                        }}
                        style={{ flex: 1 }}
                      />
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
            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? 'Saving…' : (editingId ? 'Save Form' : 'Create Form')}
            </button>
            {editingId && (
              <button type="button" className="btn" onClick={() => { setEditingId(null); setFormDraft({ ...EMPTY_FORM }); resetFieldBuilder(); setTab('list'); }}>
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>
      )}

      {tab === 'list' && (
      <>
      <div className="card">
        <h2>Configured Forms &amp; Polls ({forms.length})</h2>
        <div role="region" tabIndex={0} aria-label="Configured Forms & Polls" style={{ overflowX: 'auto' }}>
        <table aria-label="Configured Forms & Polls">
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
                <td><span className="badge draft">{frm.form_kind === 'poll' ? 'Opinion Poll' : 'Form'}</span></td>
                <td>{frm.submission_count || 0}</td>
                <td><span className={`badge ${frm.is_public ? 'active' : 'disabled'}`}>{frm.is_public ? 'Public' : 'Hidden'}</span></td>
                <td>
                  <div className="actions">
                    <button type="button" className="btn sm primary" aria-label={`Responses for ${frm.title}`} onClick={() => loadSubmissions(frm)}>Responses</button>
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`Edit form ${frm.title}`}
                      onClick={() => {
                        populateEditDraft(frm);
                        setTab('create', { skipUrl: true });
                        if (typeof history !== 'undefined' && typeof location !== 'undefined') {
                          const target = `/app/forms-manage/${frm.id}`;
                          if (location.pathname !== target) history.pushState(null, '', target);
                        }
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
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </div>

      {selectedForm && (
        <div className="card">
          <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
            <h2 style={{ margin: 0 }}>Responses: {selectedForm.title} ({submissions.length})</h2>
            <div className="actions">
              <a className="btn sm" href={`/api/forms/${selectedForm.id}/submissions.csv`} target="_blank" rel="noreferrer">Export CSV<span className="sr-only"> (opens in new tab)</span></a>
              <button
                type="button"
                className="btn sm"
                onClick={() => {
                  setSelectedForm(null);
                  if (typeof history !== 'undefined' && typeof location !== 'undefined' && location.pathname !== '/app/forms-manage') {
                    history.pushState(null, '', '/app/forms-manage');
                  }
                }}
              >
                Close
              </button>
            </div>
          </div>
          {submissions.length === 0 ? (
            <p className="muted">No submissions yet.</p>
          ) : (
            <>
            <div role="region" tabIndex={0} aria-label={`Responses for ${selectedForm.title}`} style={{ overflowX: 'auto' }}>
            <table aria-label={`Responses for ${selectedForm.title}`}>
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
                          <strong>{k.replace(/_/g, ' ')}:</strong>{' '}
                          {typeof v === 'object' && v !== null ? `${v.answer || ''} — ${v.explanation || ''}` : String(v || '—')}
                        </div>
                      ))}
                    </td>
                    <td>
                      <select aria-label="Status"
                        value={s.status}
                        style={{ width: 'auto', fontSize: '.82rem', padding: '2px 6px' }}
                        onChange={async (e) => {
                          await api(`/api/forms/submissions/${s.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ status: e.target.value }),
                          });
                          await loadSubmissions(selectedForm);
                        }}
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
                        <input aria-label="Staff notes"
                          style={{ fontSize: '.78rem', padding: '3px 6px', width: 170 }}
                          placeholder="Staff notes…"
                          defaultValue={s.staff_notes || ''}
                          onBlur={async (e) => {
                            const val = e.target.value;
                            if (val === (s.staff_notes || '')) return;
                            await api(`/api/forms/submissions/${s.id}`, {
                              method: 'PATCH',
                              body: JSON.stringify({ staff_notes: val }),
                            });
                          }}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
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
