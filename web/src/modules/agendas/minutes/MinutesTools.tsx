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
import BusyButton from '../../../core/BusyButton.jsx';
import { FileButton } from '../../../core/FileInput.jsx';
import { useAllBoards } from '../AllBoards.jsx';
import MoreDetails from '../MoreDetails.jsx';
import type { Agenda } from '../types.js';
import type useMinutesPdf from './useMinutesPdf.js';
import type useOrdinanceHistory from './useOrdinanceHistory.js';

interface MinutesToolsProps {
  agenda: Agenda;
  history: ReturnType<typeof useOrdinanceHistory>;
  pdf: ReturnType<typeof useMinutesPdf>;
}

/** For minutes that were written elsewhere, and for looking up an ordinance. */
export default function MinutesTools({ agenda, history, pdf }: MinutesToolsProps) {
  const allBoards = useAllBoards();
  const { showOrdinances, toggleOrdinances } = history;
  const { uploadingMinutes, handleUploadMinutesPdf, handleRevertMinutesPdf } = pdf;
  return (
    <MoreDetails label={allBoards ? 'Other tools (ready-made PDF, ordinance history)' : 'Other tools (ready-made PDF)'}>
    <div className="actions gap-above-sm">
      {allBoards && <button type="button" className="btn sm" aria-expanded={showOrdinances} onClick={toggleOrdinances}>
        {showOrdinances ? 'Hide Ordinance History' : 'Ordinance Passage History'}
      </button>}
      <FileButton
        kind="agenda_pdf"
        busy={uploadingMinutes}
        onChange={async (e) => {
          const file = e.target.files?.[0];
          e.target.value = '';
          await handleUploadMinutesPdf(file);
        }}
      >
        {uploadingMinutes ? 'Uploading…' : (agenda.has_uploaded_minutes ? 'Replace Pre-Made Minutes PDF' : 'Upload Pre-Made Minutes PDF')}
      </FileButton>
      {agenda.has_uploaded_minutes && (
        <BusyButton
          type="button"
          className="btn sm danger"
          busy={uploadingMinutes}
          onClick={handleRevertMinutesPdf}
        >
          Revert to Generated Minutes ({agenda.uploaded_minutes_name || 'PDF'})
        </BusyButton>
      )}
    </div>
    </MoreDetails>
  );
}
