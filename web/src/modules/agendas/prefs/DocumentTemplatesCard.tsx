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
import type { DocumentTemplate } from '../types.js';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';

/** A template as the edit form holds it: the kind is whatever the list of choices answers. */
type TemplateDraft = Omit<DocumentTemplate, 'doc_kind'> & { doc_kind: string };

export default function DocumentTemplatesCard() {
  const [docTemplates, setDocTemplates] = useState<DocumentTemplate[]>([]);
  const [editing, setEditing] = useState<TemplateDraft | null>(null);
  const [newName, setNewName] = useState('');
  const [newKind, setNewKind] = useState('resolution');
  const [newBody, setNewBody] = useState('');
  const [msg, setMsg] = useState('');
  useSpokenMessage(msg);
  const [err, setErr] = useState<string | Error>('');
  const [createErr, setCreateErr] = useState<Error | null>(null);
  const editHeadingRef = useViewFocus(editing?.id);

  const fetchTemplates = useCallback(async () => {
    setDocTemplates(await api('/api/agendas/doc-templates'));
  }, []);
  const { loading, loadError: loadErr, reload: load } = useLoad(fetchTemplates, 'The templates could not be loaded.');

  return (
    <div className="card">
      <h2>Document Templates (Resolutions &amp; Ordinances)</h2>
      <p className="muted flush-top">
        Customize boilerplate templates for Resolutions, Ordinances, Proclamations, and Staff Memos.
        Supported placeholders: <code>{'{{city_name}}'}</code>, <code>{'{{doc_number}}'}</code>, <code>{'{{title}}'}</code>, <code>{'{{meeting_date}}'}</code>, <code>{'{{effective_date}}'}</code>, <code>{'{{passed_date}}'}</code>, <code>{'{{effective_clause}}'}</code>, <code>{'{{city_name_caps}}'}</code>.
      </p>
      {loading && !docTemplates.length ? (
        <div role="status" aria-live="polite" className="muted">Loading…</div>
      ) : (
        <div className="stack gap-below">
          {docTemplates.map((t) => (
            <div key={t.id} className="surface box-pad">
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
                      await load();
                    } catch (error) {
                      // What a failed request or upload throws is an Error.
                      setErr(error as Error);
                    }
                  }}
                >
                  <h3 ref={editHeadingRef} tabIndex={-1} className="block-title">Edit {t.name}</h3>
                  <div className="row gap-below">
                    <div className="field field-main">
                      <label htmlFor="agendaprefspage-name">Name (required)</label>
                      <input id="agendaprefspage-name" required value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
                    </div>
                    <div className="field field-sm">
                      <label htmlFor="agendaprefspage-kind">Kind</label>
                      <select id="agendaprefspage-kind" value={editing.doc_kind} onChange={(e) => setEditing({ ...editing, doc_kind: e.target.value })}>
                        <option value="resolution">resolution</option>
                        <option value="ordinance">ordinance</option>
                        <option value="proclamation">proclamation</option>
                        <option value="memo">memo</option>
                      </select>
                    </div>
                  </div>
                  <div className="field gap-below">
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
                <div className="between align-top">
                  <div>
                    <strong>{t.name}</strong> <span className="badge">{t.doc_kind}</span>
                    {t.description && <div className="muted subtitle">{t.description}</div>}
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
        <summary className="strong">+ Create New Document Template</summary>
        <form
          className="gap-above-sm"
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
              setCreateErr(error as Error);
            }
          }}
        >
          <div className="row gap-below">
            <div className="field field-main">
              <label htmlFor="agendaprefspage-template-name">Template Name (required)</label>
              <input id="agendaprefspage-template-name" required placeholder="e.g. Budget Amendment Resolution" value={newName} onChange={(e) => setNewName(e.target.value)} />
            </div>
            <div className="field field-sm">
              <label htmlFor="agendaprefspage-kind-2">Kind</label>
              <select id="agendaprefspage-kind-2" value={newKind} onChange={(e) => setNewKind(e.target.value)}>
                <option value="resolution">resolution</option>
                <option value="ordinance">ordinance</option>
                <option value="proclamation">proclamation</option>
                <option value="memo">memo</option>
              </select>
            </div>
          </div>
          <div className="field gap-below">
            <label htmlFor="agendaprefspage-template-body-2">Template Body (required)</label>
            <textarea id="agendaprefspage-template-body-2" rows={5} required placeholder="WHEREAS, ..." value={newBody} onChange={(e) => setNewBody(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Create Template</button>
          <FormError error={createErr} fields={{ name: 'agendaprefspage-template-name', doc_kind: 'agendaprefspage-kind-2', body_template: 'agendaprefspage-template-body-2' }} />
        </form>
      </details>
      {loadErr && <LoadError message={loadErr} onRetry={load} />}
      {msg && <div className="ok-msg">{msg}</div>}
      {err && !editing && <div role="alert" className="error-msg">{typeof err === 'string' ? err : err.message}</div>}
    </div>
  );
}
