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

import React, { useRef, useState } from 'react';
import { usePagination } from '../../core/Pagination.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { useResultAnnouncement, countFound } from '../../public/useResultAnnouncement.js';
import LiveVotingBoardModal from './LiveVotingBoardModal.jsx';
import MeetingRecording from './public/MeetingRecording.jsx';
import AgendaList from './public/AgendaList.jsx';
import AgendaDetailView from './public/AgendaDetailView.jsx';
import { useAgendaList } from './public/useAgendaList.js';
import { useAgendaDetail } from './public/useAgendaDetail.js';
import { useCommentDraft } from './public/useCommentDraft.js';
import { parseTimestampSeconds } from './public/media.js';

export default function AgendasPublicTab({ me, onRequireAuth, initialItemId = '', onItemChange }) {
  const [activeMedia, setActiveMedia] = useState(null);
  const [mediaStartSec, setMediaStartSec] = useState(0);
  const [liveBoardOpen, setLiveBoardOpen] = useState(false);
  const draft = useCommentDraft(me);
  const detail = useAgendaDetail(initialItemId, draft.resetComment);
  const { selectedAgendaId, setSelectedAgendaId, agendaDetail, setAgendaDetail, openAgendaDetail } = detail;
  const listHeadingRef = useRef(null);
  // Opening focuses the heading; closing returns to the button that opened it.
  const detailHeadingRef = useViewFocus(selectedAgendaId, { fallbackRef: listHeadingRef, focusOnMount: true });
  const mediaHeadingRef = useViewFocus(activeMedia ? `${activeMedia.id}:${mediaStartSec}` : null);
  usePageTitle(selectedAgendaId ? agendaDetail?.title : null);
  const list = useAgendaList();
  const { q, bodyFilter, yearFilter, loading, filtered, companionKeys, updatingKeys, archivedKeys } = list;
  const pg = usePagination(filtered, 25);
  useResultAnnouncement(`${q}|${bodyFilter}|${yearFilter}`, loading ? null : countFound(filtered.length, 'meeting'));

  function jumpToTimestamp(agendaObj, tsRaw) {
    setMediaStartSec(parseTimestampSeconds(tsRaw));
    setActiveMedia(agendaObj);
  }

  const view = {
    companionKeys, updatingKeys, archivedKeys, activeMedia, setActiveMedia, setMediaStartSec,
    selectedAgendaId, setSelectedAgendaId, openAgendaDetail, onItemChange, me,
  };

  return (
    <div className="card">
      {!selectedAgendaId && <AgendaList list={list} pg={pg} view={view} headingRef={listHeadingRef} />}

      {activeMedia && (
        <MeetingRecording media={activeMedia} startSec={mediaStartSec} headingRef={mediaHeadingRef} onClose={() => setActiveMedia(null)} />
      )}

      {selectedAgendaId && (
        <AgendaDetailView
          me={me}
          onRequireAuth={onRequireAuth}
          detail={detail}
          draft={draft}
          headingRef={detailHeadingRef}
          onBack={() => {
            setSelectedAgendaId(null);
            onItemChange?.('');
          }}
          onLiveBoard={() => setLiveBoardOpen(true)}
          onJump={jumpToTimestamp}
          onSubmit={(e) => draft.submitPublicComment(e, { onRequireAuth, selectedAgendaId, setAgendaDetail })}
        />
      )}
      <LiveVotingBoardModal agendaId={selectedAgendaId} open={liveBoardOpen} onClose={() => setLiveBoardOpen(false)} />
    </div>
  );
}
