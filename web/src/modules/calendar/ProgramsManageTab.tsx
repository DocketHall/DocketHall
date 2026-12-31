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

import React, { useMemo } from 'react';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePagination } from '../../core/Pagination.jsx';
import { listOf } from '../../core/loaded.js';
import { useRows } from '../../core/useApi.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import ProgramEditorForm from './programs/ProgramEditorForm.jsx';
import ProgramList from './programs/ProgramList.jsx';
import ProgramRoster from './programs/ProgramRoster.jsx';
import { PROGRAM_CATEGORIES } from './programs/programForm.js';
import useProgramEditor from './programs/useProgramEditor.js';
import useProgramRoster from './programs/useProgramRoster.js';
import type { ReservationProgramOut } from '../../core/apiTypes/index.js';

export default function ProgramsManageTab() {
  const { data, loading, error: loadError, reload } = useRows<ReservationProgramOut>('/api/calendar/programs', { fallback: 'Programs could not be loaded' });
  const programs = listOf(data);
  const programsPg = usePagination(programs, 25);

  const {
    rosterProg, closeRoster, roster, rosterPg, loadingRoster, rosterError, busyRegId,
    reloadRoster, openRoster, updateRegistration,
  } = useProgramRoster(programs);

  const {
    editingId, form, setForm, saving, saveErr, closeEditor, saveProgram, startEdit, deleteProgram,
  } = useProgramEditor({ rosterProg, closeRoster });
  const formHeadingRef = useViewFocus(editingId);
  const rosterHeadingRef = useViewFocus(rosterProg?.id);
  usePageTitle(rosterProg ? `Roster: ${rosterProg.title}` : editingId ? `Edit: ${form.title}` : '');
  const categories = useMemo(
    () => (PROGRAM_CATEGORIES.includes(form.category) ? PROGRAM_CATEGORIES : [form.category, ...PROGRAM_CATEGORIES]),
    [form.category],
  );

  useEditAddress('program', { rows: programs, editingId, open: startEdit, close: closeEditor });
  // Action Items and emails to staff open the roster of a program.
  useEditAddress('roster', { rows: programs, editingId: rosterProg?.id, open: openRoster, close: closeRoster });

  return (
    <div className="stack-lg">
      <ProgramEditorForm
        headingRef={formHeadingRef}
        editingId={editingId}
        form={form}
        setForm={setForm}
        categories={categories}
        saving={saving}
        saveErr={saveErr}
        saveProgram={saveProgram}
        closeEditor={closeEditor}
      />

      <ProgramList
        programs={programs}
        programsPg={programsPg}
        loading={loading}
        loadError={loadError}
        reload={reload}
        openRoster={openRoster}
        startEdit={startEdit}
        deleteProgram={deleteProgram}
      />

      {rosterProg && (
        <ProgramRoster
          headingRef={rosterHeadingRef}
          rosterProg={rosterProg}
          roster={roster}
          rosterPg={rosterPg}
          rosterError={rosterError}
          loadingRoster={loadingRoster}
          busyRegId={busyRegId}
          reloadRoster={reloadRoster}
          updateRegistration={updateRegistration}
          onClose={closeRoster}
        />
      )}
    </div>
  );
}
