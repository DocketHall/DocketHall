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

import { useWatch } from 'react-hook-form';
import DataTable from '../../../../core/DataTable.jsx';
import RequiredMark from '../../../../core/RequiredMark.jsx';
import Field from '../../../../core/Field.jsx';
import Tag from '../../../../core/Tag.jsx';
import { api, formatDateOnly } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_BOARD } from './constants.js';
import type { BoardSeat } from '../../types.js';
import { useOpenRow, useRowForm } from '../../rowForm.js';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';

export default function BoardsTab({ boards }: { boards: BoardSeat[] }) {
  const { row, open, close, headingRef } = useOpenRow('board', boards);
  const form = useRowForm({
    path: '/api/directory/boards', area: '/api/directory', blank: EMPTY_BOARD, row, added: 'Board seat added', updated: 'Board seat updated', onClose: close,
  });
  const [vacant, member] = useWatch({ control: form.control, name: ['is_vacant', 'member_name'] });
  const needsSeat = vacant && !member.trim();
  return (
    <>
      <CreatePanel label="+ Add Board Member" editing={Boolean(row)} savedCount={boards.length}>
        <div className="card">
          <h2 ref={headingRef} tabIndex={-1}>{row ? 'Edit Board / Commission Seat' : 'Add Board or Commission Member'}</h2>
          <Form of={form}>
            <div className="row gap-below">
              <Field label="Board / Commission" className="field-md" required>
                <input id="directorymanagepage-board-commission" placeholder="e.g. Planning Commission" {...form.register('board_name')} />
              </Field>
              <div className="field field-sm">
                <label htmlFor="directorymanagepage-seat-role">Seat / Role{needsSeat && <RequiredMark />}</label>
                <input id="directorymanagepage-seat-role" required={needsSeat} placeholder="e.g. Chair — Seat 1" {...form.register('seat_name')} />
              </div>
              <div className="field field-md">
                <label htmlFor="directorymanagepage-member-name">Member Name{!vacant && <RequiredMark />}</label>
                <input id="directorymanagepage-member-name" required={!vacant} placeholder={vacant ? 'Leave blank if vacant' : 'e.g. Pat Lee'} {...form.register('member_name')} />
              </div>
            </div>
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="directorymanagepage-email">Email</label>
                <input id="directorymanagepage-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('email')} />
              </div>
              <div className="field input-sm">
                <label htmlFor="directorymanagepage-term-start">Term Start</label>
                <input id="directorymanagepage-term-start" type="date" {...form.register('term_start')} />
              </div>
              <div className="field input-sm">
                <label htmlFor="directorymanagepage-term-end">Term End</label>
                <input id="directorymanagepage-term-end" type="date" {...form.register('term_end')} />
              </div>
              <div className="field field-sm">
                <label htmlFor="directorymanagepage-notes">Notes</label>
                <input id="directorymanagepage-notes" {...form.register('notes')} />
              </div>
              <div className="field input-xs">
                <label htmlFor="directorymanagepage-order">Order</label>
                <input id="directorymanagepage-order" type="number" {...form.register('sort_order')} />
              </div>
            </div>
            <div className="cluster-section">
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('is_vacant')} />
                <span>Vacant Seat (Seeking Applicants)</span>
              </label>
              <label className="check-option">
                <input type="checkbox" className="keep-size" {...form.register('is_public')} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={form.busy}>{row ? 'Save Seat' : 'Add Seat'}</BusyButton>
              {row && <button type="button" className="btn" onClick={close}>Cancel</button>}
            </div>
          </Form>
        </div>
      </CreatePanel>
      <div className="card">
        <h2>Boards &amp; Commissions Roster ({boards.length})</h2>
        <div role="region" aria-label="Boards & Commissions Roster" tabIndex={0} className="scroll-x">
        <DataTable aria-label="Boards & Commissions Roster">
          <thead><tr><th scope="col">Board &amp; Seat</th><th scope="col">Member</th><th scope="col">Term</th><th scope="col">Actions</th></tr></thead>
          <tbody>
            {boards.map((b) => (
              <tr key={b.id}>
                <td><strong>{b.board_name}</strong><div className="muted small-text">{b.seat_name || 'Member'}</div></td>
                <td>{b.is_vacant ? <Tag tone="warn">Vacant Seat</Tag> : (b.member_name || '—')}</td>
                <td className="small-text">
                  {formatDateOnly(b.term_start, '—')} &rarr; {formatDateOnly(b.term_end, '—')}
                  {b.term_state && <div><Tag tone="warn">{b.term_state === 'ended' ? 'Term Ended' : 'Term Ends Soon'}</Tag></div>}
                </td>
                <td>
                  <RowActions label={`More actions for ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`}>
                    <button type="button" className="btn sm" aria-label={`Edit ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`} onClick={() => open(b)}>Edit</button>
                    <button type="button" className="btn sm danger" aria-label={`Delete ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`} onClick={async () => { await api(`/api/directory/boards/${b.id}`, { method: 'DELETE' }); await refresh('/api/directory'); }}>Delete</button>
                  </RowActions>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      </div>
    </>
  );
}
