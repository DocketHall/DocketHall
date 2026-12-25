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

import React from 'react';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import DataTable from '../../../core/DataTable.jsx';
import { api, formatTime12h } from '../../../core/api.js';
import LoadError from '../../../core/LoadError.jsx';
import { announce } from '../../../core/announce.js';
import { holdFocus } from '../../../core/holdFocus.js';
import type { MeetingTemplate } from '../types.js';

interface MeetingTemplatesCardProps {
  templates: MeetingTemplate[];
  tplLoading: boolean;
  tplErr: string;
  loadTemplates: () => Promise<void>;
}

export default function MeetingTemplatesCard({ templates, tplLoading, tplErr, loadTemplates }: MeetingTemplatesCardProps) {
  return (
    <div className="card">
      <h2>Meeting Templates</h2>
      <p className="muted flush-top">
        Reusable templates available when creating a new agenda. You can also save any agenda as a template from its detail page.
      </p>
      {tplLoading && !templates.length ? (
        <div role="status" aria-live="polite" className="muted">Loading…</div>
      ) : tplErr ? (
        <LoadError message={tplErr} onRetry={loadTemplates} />
      ) : !templates.length ? (
        <div className="muted">No saved meeting templates.</div>
      ) : (
        <div role="region" tabIndex={0} aria-label="Meeting Templates" className="scroll-x">
        <DataTable aria-label="Meeting Templates">
          <thead>
            <tr><th scope="col">Template Name</th><th scope="col">Body</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            {templates.map(t => (
              <tr key={t.id}>
                <td>{t.name}</td>
                <td>{t.body || '—'}</td>
                <td>{t.meeting_time ? formatTime12h(t.meeting_time) : '—'}</td>
                <td>{t.item_count}</td>
                <td>
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Delete template ${t.name}`}
                    data-focus-group="meeting-template"
                    onClick={async (e) => {
                      const restore = holdFocus(e.currentTarget);
                      if (!(await confirmAction(`Delete template "${t.name}"?`))) return;
                      await api(`/api/agendas/templates/${t.id}`, { method: 'DELETE' });
                      await loadTemplates();
                      announce(`Deleted template ${t.name}`);
                      restore();
                    }}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
