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

import React, { useMemo, useRef, useState } from 'react';
import { usePagination } from '../../core/Pagination.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { useResultAnnouncement, countFound } from '../../public/useResultAnnouncement.js';
import LiveVotingBoardModal from './LiveVotingBoardModal.jsx';
import MeetingRecording from './public/MeetingRecording.jsx';
import AgendaList from './public/AgendaList.jsx';
import AgendaDetailView from './public/AgendaDetailView.jsx';
import { filterMeetings, NO_FILTER, useAgendaList, useCompanions } from './public/useAgendaList.js';
import { useAgendaDetail } from './public/useAgendaDetail.js';
import { useCommentDraft } from './public/useCommentDraft.js';
import { parseTimestampSeconds } from './public/media.js';
import type { UserPayload } from '../../core/types.js';
import type { PublicAgenda } from './types.js';
import type { BoardAddressOut } from '../../core/apiTypes/index.js';
import { usePublicApi } from '../../core/usePublicApi.js';
import { listOf } from '../../core/loaded.js';
import type { MeetingFilter } from './public/useAgendaList.js';
import type { Media } from './public/MeetingRecording.jsx';
import type { RequireAuth } from './public/useCommentDraft.js';
import LoadError from '../../core/LoadError.jsx';
import NotFoundNote from '../../core/NotFoundNote.jsx';

interface AgendasPublicTabProps {
  me?: UserPayload | null;
  onRequireAuth?: RequireAuth;
  initialItemId?: string | number | null;
  onItemChange?: (slug: string) => void;
}

/** The board that the address names, as in /agendas/planning-commission. A number names one meeting. */
function useBoardAddress(slug: string) {
  const named = Boolean(slug) && !Number(slug);
  const { data, error, reload } = usePublicApi<BoardAddressOut[]>('/api/agendas/boards/public', {
    ifRefused: [], fallback: 'The boards could not be loaded.',
  });
  const boards = listOf(data);
  const board = named ? boards.find((b) => b.slug === slug) : undefined;
  return { board, unknown: named && Boolean(data) && !board, failed: named && !data ? error : '', reload, slugOf: (name: string) => boards.find((b) => b.name === name)?.slug || '' };
}

export default function AgendasPublicTab({ me, onRequireAuth, initialItemId = '', onItemChange }: AgendasPublicTabProps) {
  const [activeMedia, setActiveMedia] = useState<Media | null>(null);
  const [mediaStartSec, setMediaStartSec] = useState(0);
  const [liveBoardOpen, setLiveBoardOpen] = useState(false);
  const detail = useAgendaDetail(initialItemId);
  const { selectedAgendaId, setSelectedAgendaId, agendaDetail, changeDetail, openAgendaDetail } = detail;
  const draft = useCommentDraft({ me, agendaId: selectedAgendaId, changeDetail });
  const listHeadingRef = useRef<HTMLParagraphElement>(null);
  // Opening focuses the heading; closing returns to the button that opened it.
  // The hook only focuses what the ref holds, and allows for it holding nothing.
  const detailHeadingRef = useViewFocus(selectedAgendaId, { fallbackRef: listHeadingRef, focusOnMount: true });
  const mediaHeadingRef = useViewFocus(activeMedia ? `${activeMedia.id}:${mediaStartSec}` : null);
  const { board, unknown: unknownBoard, failed: boardsFailed, reload: reloadBoards, slugOf } = useBoardAddress(String(initialItemId || ''));
  usePageTitle(selectedAgendaId ? agendaDetail?.title : board?.name);
  const list = useAgendaList();
  const companions = useCompanions();
  const [typed, setTyped] = useState(NO_FILTER);
  const filter = useMemo(() => (board ? { ...typed, body: board.name } : typed), [board, typed]);
  // The board whose meetings were listed when one of them was opened.
  const [cameFrom, setCameFrom] = useState('');

  /** A chosen board goes into the address, so that it can be linked to. */
  const setFilter = (next: MeetingFilter) => {
    const slug = slugOf(next.body);
    if (onItemChange && next.body !== filter.body && (slug || board)) {
      setTyped({ ...next, body: slug ? '' : next.body });
      onItemChange(slug);
    } else setTyped(board ? { ...next, body: '' } : next);
  };
  const filtered = useMemo(() => filterMeetings(list.agendas, filter), [list.agendas, filter]);
  // The meetings to come are all shown; only the earlier ones are paged.
  const past = useMemo(() => filtered.filter((a) => !a.upcoming), [filtered]);
  const pg = usePagination(past, 10);
  useResultAnnouncement(`${filter.q}|${filter.body}|${filter.year}`, list.loading ? null : countFound(filtered.length, 'meeting'));

  const play = (meeting: Media | null, from = 0) => {
    setMediaStartSec(from);
    setActiveMedia(meeting);
  };

  return (
    <div className="card">
      {boardsFailed && <LoadError message={boardsFailed} onRetry={reloadBoards} />}
      {unknownBoard && <NotFoundNote what="board" />}
      {detail.missing && Boolean(Number(initialItemId)) && <NotFoundNote what="meeting" />}
      {!selectedAgendaId && (
        <AgendaList
          list={list}
          filter={filter}
          onFilter={setFilter}
          filtered={filtered}
          pg={pg}
          headingRef={listHeadingRef}
          companions={companions}
          playingId={activeMedia?.id}
          onPlay={(meeting) => play(meeting)}
          onOpen={(id) => { setCameFrom(board?.slug || ''); openAgendaDetail(id); onItemChange?.(String(id)); }}
          me={me}
        />
      )}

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
            onItemChange?.(cameFrom);
          }}
          onLiveBoard={() => setLiveBoardOpen(true)}
          onJump={(meeting: PublicAgenda, timestamp: string) => play(meeting, parseTimestampSeconds(timestamp))}
        />
      )}
      {liveBoardOpen && <LiveVotingBoardModal agendaId={selectedAgendaId} onClose={() => setLiveBoardOpen(false)} />}
    </div>
  );
}
