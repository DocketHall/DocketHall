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
import Tag from '../../../core/Tag.jsx';
import { api } from '../../../core/api.js';
import LoadError from '../../../core/LoadError.jsx';
import { announce } from '../../../core/announce.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useEditAddress } from '../../../core/useEditAddress.js';
import { listOf, refresh } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';
import { inWords } from '../../../core/words.js';
import type { DocTemplateOut } from '../../../core/apiTypes/index.js';
import { EditTemplateForm, NewTemplateForm } from './DocumentTemplateForms.jsx';

export default function DocumentTemplatesCard() {
  const { data, loading, error: loadErr, reload } = useApi<DocTemplateOut[]>('/api/agendas/doc-templates', { fallback: 'The templates could not be loaded.' });
  const docTemplates = listOf(data);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [msg, setMsg] = useState('');
  useSpokenMessage(msg);
  const editHeadingRef = useViewFocus(editingId);

  useEditAddress('template', {
    rows: docTemplates, editingId, open: (t) => setEditingId(t.id), close: () => setEditingId(null),
  });

  return (
    <div className="card">
      <h2>Document Templates (Resolutions &amp; Ordinances)</h2>
      <p className="muted flush-top">
        Customize boilerplate templates for Resolutions, Ordinances, Proclamations, and Staff Memos.
        Supported placeholders: <code>{'{{city_name}}'}</code>, <code>{'{{doc_number}}'}</code>, <code>{'{{title}}'}</code>, <code>{'{{meeting_date}}'}</code>, <code>{'{{effective_date}}'}</code>, <code>{'{{passed_date}}'}</code>, <code>{'{{effective_clause}}'}</code>, <code>{'{{city_name_caps}}'}</code>.
      </p>
      {loading ? (
        <div role="status" aria-live="polite" className="muted">Loading…</div>
      ) : (
        <div className="stack gap-below">
          {docTemplates.map((t) => (
            <div key={t.id} className="surface box-pad">
              {editingId === t.id ? (
                <EditTemplateForm template={t} headingRef={editHeadingRef} onSay={setMsg} onClose={() => setEditingId(null)} />
              ) : (
                <div className="between align-top">
                  <div>
                    <strong>{t.name}</strong> <Tag>{inWords('agenda_document', t.doc_kind)}</Tag>
                    {t.description && <div className="muted subtitle">{t.description}</div>}
                  </div>
                  <div className="actions">
                    <button type="button" className="btn sm" aria-label={`Edit ${t.name}`} data-focus-key={`doctpl-edit-${t.id}`} onClick={() => setEditingId(t.id)}>Edit</button>
                    {!t.is_system && (
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete ${t.name}`}
                        data-focus-group="doc-template"
                        onClick={async (e) => {
                          const restore = holdFocus(e.currentTarget);
                          await api(`/api/agendas/doc-templates/${t.id}`, { method: 'DELETE' });
                          await refresh('/api/agendas');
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
        <NewTemplateForm onSay={setMsg} />
      </details>
      {loadErr && <LoadError message={loadErr} onRetry={reload} />}
      {msg && <div className="ok-msg">{msg}</div>}
    </div>
  );
}
