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

import React, { useCallback, useState } from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { api } from '../../../core/api.js';
import LoadError from '../../../core/LoadError.jsx';
import { announce } from '../../../core/announce.js';
import FormError from '../../../core/FormError.jsx';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useLoad } from '../../../core/useLoad.js';

export default function DocumentTemplatesCard() {
  const [docTemplates, setDocTemplates] = useState([]);
  const [editing, setEditing] = useState(null);
  const [newName, setNewName] = useState('');
  const [newKind, setNewKind] = useState('resolution');
  const [newBody, setNewBody] = useState('');
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState(/** @type {string | Error} */ (''));
  const [createErr, setCreateErr] = useState(null);
  const editHeadingRef = useViewFocus(editing?.id);

  const fetchTemplates = useCallback(async () => {
    setDocTemplates(await api('/api/agendas/doc-templates'));
  }, []);
  const { loading, loadError: loadErr, reload: load } = useLoad(fetchTemplates, 'The templates could not be loaded.');

  return (
    <div className="card" style={{ marginTop: '1rem' }}>
      <h2>Document Templates (Resolutions &amp; Ordinances)</h2>
      <p className="muted" style={{ marginTop: 0 }}>
        Customize boilerplate templates for Resolutions, Ordinances, Proclamations, and Staff Memos.
        Supported placeholders: <code>{'{{city_name}}'}</code>, <code>{'{{doc_number}}'}</code>, <code>{'{{title}}'}</code>, <code>{'{{meeting_date}}'}</code>, <code>{'{{effective_date}}'}</code>.
      </p>
      {loading && !docTemplates.length ? (
        <div role="status" aria-live="polite" className="muted">Loading…</div>
      ) : (
        <div className="stack" style={{ gap: '.75rem', marginBottom: '1rem' }}>
          {docTemplates.map((t) => (
            <div key={t.id} style={{ border: '1px solid var(--cd-slate-300)', borderRadius: 6, padding: '.75rem', background: 'var(--cd-slate-50)' }}>
              {editing?.id === t.id ? (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setErr('');
                    setMsg('');
                    try {
                      await api(`/api/agendas/doc-templates/${t.id}`, {
                        method: 'PATCH',
                        body: JSON.stringify({
                          name: editing.name,
                          doc_kind: editing.doc_kind,
                          description: editing.description,
                          body_template: editing.body_template,
                        }),
                      });
                      setEditing(null);
                      setMsg(`Saved "${editing.name}".`);
                      announce(`Saved template ${editing.name}`);
                      await load();
                    } catch (error) {
                      setErr(error);
                    }
                  }}
                >
                  <h3 ref={editHeadingRef} tabIndex={-1} style={{ marginTop: 0, fontSize: '1rem' }}>Edit {t.name}</h3>
                  <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
                    <div className="field" style={{ flex: 2 }}>
                      <label htmlFor="agendaprefspage-name">Name (required)</label>
                      <input id="agendaprefspage-name" required value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
                    </div>
                    <div className="field" style={{ flex: 1 }}>
                      <label htmlFor="agendaprefspage-kind">Kind</label>
                      <select id="agendaprefspage-kind" value={editing.doc_kind} onChange={(e) => setEditing({ ...editing, doc_kind: e.target.value })}>
                        <option value="resolution">resolution</option>
                        <option value="ordinance">ordinance</option>
                        <option value="proclamation">proclamation</option>
                        <option value="memo">memo</option>
                      </select>
                    </div>
                  </div>
                  <div className="field" style={{ marginBottom: '.5rem' }}>
                    <label htmlFor="agendaprefspage-template-body">Template Body (required)</label>
                    <textarea id="agendaprefspage-template-body" rows={6} required value={editing.body_template} onChange={(e) => setEditing({ ...editing, body_template: e.target.value })} />
                  </div>
                  <div className="actions">
                    <button type="submit" className="btn sm primary">Save Template</button>
                    <button type="button" className="btn sm" onClick={() => setEditing(null)}>Cancel</button>
                  </div>
                  <FormError error={err} fields={{ name: 'agendaprefspage-name', doc_kind: 'agendaprefspage-kind', body_template: 'agendaprefspage-template-body' }} />
                </form>
              ) : (
                <div className="between" style={{ alignItems: 'flex-start', gap: '1rem' }}>
                  <div>
                    <strong>{t.name}</strong> <span className="badge">{t.doc_kind}</span>
                    {t.description && <div className="muted" style={{ fontSize: '.85rem', marginTop: '.2rem' }}>{t.description}</div>}
                  </div>
                  <div className="actions">
                    <button type="button" className="btn sm" aria-label={`Edit ${t.name}`} data-focus-key={`doctpl-edit-${t.id}`} onClick={() => setEditing({ ...t })}>Edit</button>
                    {!t.is_system && (
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete ${t.name}`}
                        data-focus-group="doc-template"
                        onClick={async (e) => {
                          const restore = holdFocus(e.currentTarget);
                          if (!(await confirmAction(`Delete document template "${t.name}"?`))) return;
                          await api(`/api/agendas/doc-templates/${t.id}`, { method: 'DELETE' });
                          await load();
                          announce(`Deleted template ${t.name}`);
                          restore();
                        }}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <details>
        <summary style={{ cursor: 'pointer', fontWeight: 600 }}>+ Create New Document Template</summary>
        <form
          style={{ marginTop: '.6rem' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setCreateErr(null);
            setMsg('');
            try {
              await api('/api/agendas/doc-templates', {
                method: 'POST',
                body: JSON.stringify({ name: newName.trim(), doc_kind: newKind, body_template: newBody }),
              });
              setNewName('');
              setNewBody('');
              setMsg('Created document template.');
              await load();
            } catch (error) {
              setCreateErr(error);
            }
          }}
        >
          <div className="row" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
            <div className="field" style={{ flex: 2 }}>
              <label htmlFor="agendaprefspage-template-name">Template Name (required)</label>
              <input id="agendaprefspage-template-name" required placeholder="e.g. Budget Amendment Resolution" value={newName} onChange={(e) => setNewName(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1 }}>
              <label htmlFor="agendaprefspage-kind-2">Kind</label>
              <select id="agendaprefspage-kind-2" value={newKind} onChange={(e) => setNewKind(e.target.value)}>
                <option value="resolution">resolution</option>
                <option value="ordinance">ordinance</option>
                <option value="proclamation">proclamation</option>
                <option value="memo">memo</option>
              </select>
            </div>
          </div>
          <div className="field" style={{ marginBottom: '.5rem' }}>
            <label htmlFor="agendaprefspage-template-body-2">Template Body (required)</label>
            <textarea id="agendaprefspage-template-body-2" rows={5} required placeholder="WHEREAS, ..." value={newBody} onChange={(e) => setNewBody(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Create Template</button>
          <FormError error={createErr} fields={{ name: 'agendaprefspage-template-name', doc_kind: 'agendaprefspage-kind-2', body_template: 'agendaprefspage-template-body-2' }} />
        </form>
      </details>
      {loadErr && <LoadError message={loadErr} onRetry={load} />}
      {msg && <div role="status" className="ok-msg" style={{ marginTop: '.5rem' }}>{msg}</div>}
      {err && !editing && <div role="alert" className="error-msg" style={{ marginTop: '.5rem' }}>{typeof err === 'string' ? err : err.message}</div>}
    </div>
  );
}
