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

import DataTable from '../../../../core/DataTable.jsx';
import RequiredMark from '../../../../core/RequiredMark.jsx';
import Field from '../../../../core/Field.jsx';
import Tag from '../../../../core/Tag.jsx';
import { api, formatDateOnly } from '../../../../core/api.js';
import { refresh } from '../../../../core/loaded.js';
import CreatePanel from '../../../../core/CreatePanel.jsx';
import { changedFields, formPayload } from '../../../../core/formFields.js';
import BusyButton from '../../../../core/BusyButton.jsx';
import FormError from '../../../../core/FormError.jsx';
import RowActions from '../../../../core/RowActions.jsx';
import { EMPTY_BOARD } from './constants.js';
import type { DirectoryVm } from './useDirectoryEditors.js';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';

export default function BoardsTab({ vm }: { vm: DirectoryVm }) {
  const { editBoardId, boards, boardHeadingRef, setBoardError, boardForm, setBusy, openedRef, showToast, setBoardForm, setEditBoardId, boardError, busy, openBoard } = vm;
  return (
    <>
      <CreatePanel label="+ Add Board Member" editing={Boolean(editBoardId)} savedCount={boards.length}>
        <div className="card">
          <h2 ref={boardHeadingRef} tabIndex={-1}>{editBoardId ? 'Edit Board / Commission Seat' : 'Add Board or Commission Member'}</h2>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setBoardError(null);
              setBusy(true);
              try {
                const payload = formPayload(EMPTY_BOARD, boardForm);
                if (editBoardId) {
                  const opened = openedRef.current.board!; // kept when the seat was opened
                  await api(`/api/directory/boards/${editBoardId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, formPayload(EMPTY_BOARD, opened))), opened });
                  showToast('Board seat updated', 'ok');
                } else {
                  await api('/api/directory/boards', { method: 'POST', body: JSON.stringify(payload) });
                  showToast('Board seat added', 'ok');
                }
                setBoardForm({ ...EMPTY_BOARD });
                setEditBoardId(null);
                await refresh('/api/directory');
              } catch (err) {
                setBoardError(err);
              } finally {
                setBusy(false);
              }
            }}
          >
            <FormError error={boardError} fields={{ board_name: 'directorymanagepage-board-commission', seat_name: 'directorymanagepage-seat-role', member_name: 'directorymanagepage-member-name', email: 'directorymanagepage-email', term_start: 'directorymanagepage-term-start', term_end: 'directorymanagepage-term-end', notes: 'directorymanagepage-notes', sort_order: 'directorymanagepage-order' }} />
            <div className="row gap-below">
              <Field label="Board / Commission" className="field-md" required>
                <input id="directorymanagepage-board-commission" placeholder="e.g. Planning Commission" value={boardForm.board_name} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, board_name: value })); }} />
              </Field>
              <div className="field field-sm">
                <label htmlFor="directorymanagepage-seat-role">Seat / Role{boardForm.is_vacant && !boardForm.member_name.trim() && <RequiredMark />}</label>
                <input id="directorymanagepage-seat-role" required={boardForm.is_vacant && !boardForm.member_name.trim()} placeholder="e.g. Chair — Seat 1" value={boardForm.seat_name} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, seat_name: value })); }} />
              </div>
              <div className="field field-md">
                <label htmlFor="directorymanagepage-member-name">Member Name{!boardForm.is_vacant && <RequiredMark />}</label>
                <input id="directorymanagepage-member-name" required={!boardForm.is_vacant} placeholder={boardForm.is_vacant ? 'Leave blank if vacant' : 'e.g. Pat Lee'} value={boardForm.member_name} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, member_name: value })); }} />
              </div>
            </div>
            <div className="row gap-below">
              <div className="field field-md">
                <label htmlFor="directorymanagepage-email">Email</label>
                <input id="directorymanagepage-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" value={boardForm.email} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, email: value })); }} />
              </div>
              <div className="field input-sm">
                <label htmlFor="directorymanagepage-term-start">Term Start</label>
                <input id="directorymanagepage-term-start" type="date" value={boardForm.term_start} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, term_start: value })); }} />
              </div>
              <div className="field input-sm">
                <label htmlFor="directorymanagepage-term-end">Term End</label>
                <input id="directorymanagepage-term-end" type="date" value={boardForm.term_end} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, term_end: value })); }} />
              </div>
              <div className="field field-sm">
                <label htmlFor="directorymanagepage-notes">Notes</label>
                <input id="directorymanagepage-notes" value={boardForm.notes} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, notes: value })); }} />
              </div>
              <div className="field input-xs">
                <label htmlFor="directorymanagepage-order">Order</label>
                <input id="directorymanagepage-order" type="number" value={boardForm.sort_order} onChange={(e) => { const { value } = e.target; setBoardForm((f) => ({ ...f, sort_order: value })); }} />
              </div>
            </div>
            <div className="cluster-section">
              <label className="check-option">
                <input type="checkbox" className="keep-size" checked={boardForm.is_vacant} onChange={(e) => { const { checked } = e.target; setBoardForm((f) => ({ ...f, is_vacant: checked })); }} />
                <span>Vacant Seat (Seeking Applicants)</span>
              </label>
              <label className="check-option">
                <input type="checkbox" className="keep-size" checked={boardForm.is_public} onChange={(e) => { const { checked } = e.target; setBoardForm((f) => ({ ...f, is_public: checked })); }} />
                <span>Visible on Public Portal</span>
              </label>
            </div>
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={busy}>{editBoardId ? 'Save Seat' : 'Add Seat'}</BusyButton>
              {editBoardId && <button type="button" className="btn" onClick={() => { setEditBoardId(null); setBoardForm({ ...EMPTY_BOARD }); }}>Cancel</button>}
            </div>
          </form>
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
                <td className="small-text">{formatDateOnly(b.term_start, '—')} &rarr; {formatDateOnly(b.term_end, '—')}</td>
                <td>
                  <RowActions label={`More actions for ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`}>
                    <button type="button" className="btn sm" aria-label={`Edit ${b.board_name} seat ${b.seat_name || b.member_name || 'member'}`} onClick={() => openBoard(b)}>Edit</button>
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
