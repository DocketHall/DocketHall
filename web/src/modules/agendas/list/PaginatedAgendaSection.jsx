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
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import DataTable from '../../../core/DataTable.jsx';
import { api, formatDate, formatTime12h, formatDateOnly } from '../../../core/api.js';
import Pagination, { usePagination } from '../../../core/Pagination.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import ActionMenu from '../../../core/ActionMenu.jsx';

export default function PaginatedAgendaSection({ sec, categories, onNavigate, onStatusChange, onReloadAll, showToast }) {
  const pg = usePagination(sec.rows, 25);
  const [busy, setBusy] = useState(false);
  const runOnce = async (action) => {
    if (busy) return;
    setBusy(true);
    try {
      await action();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <div style={{ marginBottom: '1.25rem' }}>
      <h2 style={{ marginBottom: '.5rem' }}>{sec.name} ({sec.rows.length})</h2>
      {!sec.rows.length ? (
        <p className="muted" style={{ marginTop: 0 }}>No agendas in this category.</p>
      ) : (
        <>
          <div role="region" tabIndex={0} aria-label={sec.name} style={{ overflowX: 'auto' }}>
          <DataTable aria-label={sec.name}>
            <thead>
              <tr><th scope="col">Title</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Updated</th><th scope="col">Actions</th></tr>
            </thead>
            <tbody>
              {pg.pageItems.map(a => {
                const catNames = categories.map(c => c.name);
                if (a.status && !catNames.includes(a.status)) catNames.unshift(a.status);
                return (
                  <tr key={a.id}>
                    <td>
                      <button type="button" className="link-btn" data-focus-key={`agenda-title-${a.id}`} onClick={() => onNavigate(`#agendas/${a.id}`)}>
                        {a.title}
                      </button>
                    </td>
                    <td>{a.body || '—'}</td>
                    <td>{formatDateOnly(a.meeting_date, '—')}</td>
                    <td>{a.meeting_time ? formatTime12h(a.meeting_time) : '—'}</td>
                    <td>{a.item_count}</td>
                    <td className="muted">{formatDate(a.updated_at)}</td>
                    <td>
                      <div className="actions">
                        <button type="button" className="btn sm primary" aria-label={`Open agenda ${a.title}`} data-focus-key={`agenda-open-${a.id}`} onClick={() => onNavigate(`#agendas/${a.id}`)}>Open</button>
                        <select
                          className="btn sm"
                          style={{ width: 'auto' }}
                          aria-label={`Category for ${a.title}`}
                          title="Saves when changed"
                          data-focus-key={`agenda-category-${a.id}`}
                          value={a.status || ''}
                          onChange={(e) => onStatusChange(a, e.target.value)}
                        >
                          <option value="">(No Category)</option>
                          {catNames.map(cn => <option key={cn} value={cn}>{cn}</option>)}
                        </select>
                        <ActionMenu
                          label={`More actions for agenda ${a.title}`}
                          focusGroup="agenda-remove"
                          items={[
                            {
                              label: 'Clone',
                              ariaLabel: `Clone agenda ${a.title}`,
                              disabled: busy,
                              onClick: () => runOnce(async () => {
                                const cloned = await api(`/api/agendas/${a.id}/clone`, { method: 'POST' });
                                onNavigate(`#agendas/${cloned.id}`);
                              }),
                            },
                            {
                              label: 'Delete',
                              ariaLabel: `Delete agenda ${a.title}`,
                              danger: true,
                              disabled: busy,
                              onClick: () => runOnce(async () => {
                                const restore = holdFocus();
                                if (!(await confirmAction(`Delete agenda "${a.title}"? Unique items will be moved to the Backlog; duplicate/template items will be deleted.`))) return;
                                const res = await api(`/api/agendas/${a.id}`, { method: 'DELETE' });
                                if (res?.moved_to_backlog > 0) {
                                  showToast(`Removed agenda; moved ${res.moved_to_backlog} unique item(s) to Backlog folder "${res.folder}"`, 'ok');
                                } else {
                                  showToast('Agenda removed', 'ok');
                                }
                                await onReloadAll();
                                restore();
                              }),
                            },
                          ]}
                        />
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </DataTable>
          </div>
          <Pagination
            page={pg.page}
            totalPages={pg.totalPages}
            totalItems={pg.totalItems}
            pageSize={pg.pageSize}
            onPageChange={pg.setPage}
            onPageSizeChange={pg.setPageSize}
          />
        </>
      )}
    </div>
  );
}
