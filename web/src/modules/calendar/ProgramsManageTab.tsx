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

import React, { useCallback, useMemo, useState } from 'react';
import { useEditAddress } from '../../core/useEditAddress.js';
import { usePagination } from '../../core/Pagination.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { useLoad } from '../../core/useLoad.js';
import ProgramEditorForm from './programs/ProgramEditorForm.jsx';
import ProgramList from './programs/ProgramList.jsx';
import ProgramRoster from './programs/ProgramRoster.jsx';
import { PROGRAM_CATEGORIES } from './programs/programForm.js';
import useProgramEditor from './programs/useProgramEditor.js';
import useProgramRoster from './programs/useProgramRoster.js';
import type { Program } from './types.js';
import type { ReservationProgramOut } from '../../core/apiTypes/index.js';

export default function ProgramsManageTab({ onCountChange }: { onCountChange?: (count: number) => void }) {
  const [programs, setPrograms] = useState<Program[]>([]);
  const programsPg = usePagination(programs, 25);

  const fetchPrograms = useCallback(async () => {
    const arr = await fetchAllPages<ReservationProgramOut>('/api/calendar/programs');
    setPrograms(arr);
    onCountChange?.(arr.length);
  }, [onCountChange]);
  const { loading, loadError, reload: loadPrograms } = useLoad(fetchPrograms, 'Programs could not be loaded', { quiet: true });
  const {
    rosterProg, setRosterProg, roster, rosterPg, loadingRoster, rosterError, busyRegId,
    loadRoster, openRoster, updateRegistration,
  } = useProgramRoster(loadPrograms);

  const {
    editingId, form, setForm, saving, saveErr, closeEditor, saveProgram, startEdit, deleteProgram,
  } = useProgramEditor({ rosterProg, setRosterProg, loadRoster, loadPrograms });
  const formHeadingRef = useViewFocus(editingId);
  const rosterHeadingRef = useViewFocus(rosterProg?.id);
  usePageTitle(rosterProg ? `Roster: ${rosterProg.title}` : editingId ? `Edit: ${form.title}` : '');
  const categories = useMemo(
    () => (PROGRAM_CATEGORIES.includes(form.category) ? PROGRAM_CATEGORIES : [form.category, ...PROGRAM_CATEGORIES]),
    [form.category],
  );

  useEditAddress('program', { rows: programs, editingId, open: startEdit, close: closeEditor });
  // Action Items and emails to staff open the roster of a program.
  useEditAddress('roster', { rows: programs, editingId: rosterProg?.id, open: openRoster, close: () => setRosterProg(null) });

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
        loadPrograms={loadPrograms}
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
          loadRoster={loadRoster}
          updateRegistration={updateRegistration}
          onClose={() => setRosterProg(null)}
        />
      )}
    </div>
  );
}
