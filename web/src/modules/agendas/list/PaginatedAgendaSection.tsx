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
import DataTable from '../../../core/DataTable.jsx';
import { useAllBoards } from '../AllBoards.jsx';
import { api, formatTime, formatDateOnly } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import Pagination, { usePagination } from '../../../core/Pagination.jsx';
import { holdFocus } from '../../../core/holdFocus.js';
import ActionMenu from '../../../core/ActionMenu.jsx';
import { useCloneAgenda } from '../rentalWarning.js';
import { isLate, postByText } from '../postBy.js';
import Tag from '../../../core/Tag.jsx';
import type { AgendaSummary } from '../types.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { counted } from '../../../core/words.js';
import type { AgendaDeletedOut } from '../../../core/apiTypes/index.js';

interface PaginatedAgendaSectionProps {
  sec: { name: string; rows: AgendaSummary[] };
  onNavigate: (hash: string) => void;
  showToast: ShowToast;
}

export default function PaginatedAgendaSection({ sec, onNavigate, showToast }: PaginatedAgendaSectionProps) {
  const allBoards = useAllBoards();
  const pg = usePagination(sec.rows, 25);
  const clone = useCloneAgenda(onNavigate);
  const [busy, setBusy] = useState(false);
  const runOnce = async (action: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    try {
      await action();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      showToast((err as Error).message, 'error');
    } finally {
      setBusy(false);
    }
  };
  const deadlines = sec.rows.some((a) => a.post_by);
  return (
    <div className="gap-below">
      <h2 className="gap-below">{sec.name} ({sec.rows.length})</h2>
      {!sec.rows.length ? (
        <p className="muted flush-top">No agendas in this category.</p>
      ) : (
        <>
          <div role="region" tabIndex={0} aria-label={sec.name} className="scroll-x">
          <DataTable aria-label={sec.name}>
            <thead>
              <tr><th scope="col">Title</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th>{deadlines && <th scope="col">Post By</th>}<th scope="col">Actions</th></tr>
            </thead>
            <tbody>
              {pg.pageItems.map((a: AgendaSummary) => {
                return (
                  <tr key={a.id}>
                    <td>
                      <button type="button" className="link-btn" data-focus-key={`agenda-title-${a.id}`} onClick={() => onNavigate(`#agendas/${a.id}`)}>
                        {a.title}
                      </button>
                      {a.cancelled_at && <> <Tag tone="danger">Cancelled</Tag></>}
                    </td>
                    <td>{a.body || '—'}</td>
                    <td>{formatDateOnly(a.meeting_date, '—')}</td>
                    <td>{a.meeting_time ? formatTime(a.meeting_time) : '—'}</td>
                    <td>{a.item_count}</td>
                    {deadlines && (
                      <td>
                        {a.post_by ? postByText(a.post_by) : '—'}
                        {a.post_by && isLate(a.post_by) && <> <Tag tone="warn">Late</Tag></>}
                      </td>
                    )}
                    <td>
                      <div className="actions">
                        <button type="button" className="btn sm primary" aria-label={`Open agenda ${a.title}`} data-focus-key={`agenda-open-${a.id}`} onClick={() => onNavigate(`#agendas/${a.id}`)}>Open</button>
                        <ActionMenu
                          label={`More actions for agenda ${a.title}`}
                          focusGroup="agenda-remove"
                          items={[
                            {
                              label: 'Clone',
                              ariaLabel: `Clone agenda ${a.title}`,
                              disabled: busy,
                              onClick: () => runOnce(() => clone(a.id)),
                            },
                            allBoards && {
                              label: 'Delete',
                              ariaLabel: `Delete agenda ${a.title}`,
                              danger: true,
                              disabled: busy,
                              onClick: () => runOnce(async () => {
                                const restore = holdFocus();
                                const res = await api<AgendaDeletedOut>(`/api/agendas/${a.id}`, { method: 'DELETE' });
                                if (res?.moved_to_backlog > 0) {
                                  showToast(`Removed agenda; moved ${counted(res.moved_to_backlog, 'unique item')} to Backlog folder "${res.folder}"`, 'ok');
                                } else {
                                  showToast('Agenda removed', 'ok');
                                }
                                await refresh('/api/agendas');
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
