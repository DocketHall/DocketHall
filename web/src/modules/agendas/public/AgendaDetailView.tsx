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
import LoadError from '../../../core/LoadError.jsx';
import Tag from '../../../core/Tag.jsx';
import { formatDateOnly, formatTime } from '../../../core/api.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import AgendaComments from './AgendaComments.jsx';
import { meetingDocuments } from './meetingDocuments.js';
import type { ComponentProps, FormEvent, RefObject } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { PublicAgenda } from '../types.js';
import type { RequireAuth, useCommentDraft } from './useCommentDraft.js';
import type { useAgendaDetail } from './useAgendaDetail.js';

interface AgendaDetailHeaderProps {
  me?: UserPayload | null;
  detail: ReturnType<typeof useAgendaDetail>;
  headingRef: RefObject<HTMLHeadingElement | null>;
  onBack: () => void;
  onLiveBoard: () => void;
}

function AgendaDetailHeader({ me, detail, headingRef: detailHeadingRef, onBack, onLiveBoard }: AgendaDetailHeaderProps) {
  const { agendaDetail } = detail;

  return (
    <div className="between gap-below ruled">
      <div className="cluster-tight">
        <button
          type="button"
          className="btn sm"
          onClick={onBack}
        >
          <span aria-hidden="true">←</span> Back to All Agendas
        </button>
        <div>
          <h2 ref={detailHeadingRef} tabIndex={-1} className="card-title">{agendaDetail ? agendaDetail.title : 'Agenda Details'}</h2>
          {agendaDetail && (
            <p className="muted subtitle">
              {agendaDetail.body || 'Meeting'}{agendaDetail.meeting_date ? ` · ${formatDateOnly(agendaDetail.meeting_date)}` : ''}
              {agendaDetail.meeting_time ? ` · ${formatTime(agendaDetail.meeting_time)}` : ''}
              {agendaDetail.meeting_location ? ` · ${agendaDetail.meeting_location}` : ''}
            </p>
          )}
        </div>
      </div>
      <div className="actions">
        {agendaDetail && meetingDocuments(agendaDetail).map((d) => (
          <a key={d.url} className="btn sm" href={d.url} target="_blank" rel="noreferrer">
            {d.label}<span aria-hidden="true"> ↗</span><span className="sr-only"> (opens in new tab)</span>
          </a>
        ))}
        {agendaDetail && (
          <RequestAccessibleVersionButton
            documentTitle={`${agendaDetail.title} meeting documents`}
            documents={meetingDocuments(agendaDetail)}
            me={me}
          />
        )}
        {agendaDetail?.live_board_open && (
          <button type="button" className="btn sm primary" onClick={onLiveBoard}>
            Live Voting Board
          </button>
        )}
      </div>
    </div>
  );
}

interface AgendaItemListProps {
  agenda: PublicAgenda;
  onJump: (agenda: PublicAgenda, timestamp: string) => void;
}

function AgendaItemList({ agenda: agendaDetail, onJump: jumpToTimestamp }: AgendaItemListProps) {
  return (
    <div>
      {agendaDetail.cancelled && <p className="box-pad box-warn"><strong>This meeting is cancelled.</strong></p>}
      <h3 className="panel-title">Agenda Items</h3>
      {!(agendaDetail.items || []).length ? (
        <EmptyState>No agenda items listed.</EmptyState>
      ) : (
        <ul className="indented-list small-text">
          {(agendaDetail.items || []).map((it) => (
            <li key={it.id}>
              <div className="cluster-between">
                <div>
                  {it.section && <Tag className="gap-right">{it.section}</Tag>}
                  <strong>{it.title}</strong>
                  {it.description && <div className="muted small-text">{it.description}</div>}
                </div>
                {it.video_timestamp && agendaDetail.media_url && (
                  <button
                    type="button"
                    className="btn sm"
                    aria-label={`${it.video_timestamp} — Jump to ${it.title}`}
                    onClick={() => jumpToTimestamp(agendaDetail, it.video_timestamp)}
                    title={`Jump video to ${it.video_timestamp}`}
                  >
                    <span aria-hidden="true">▶</span> {it.video_timestamp}
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

type HeaderProps = ComponentProps<typeof AgendaDetailHeader>;

interface OwnProps extends HeaderProps, Pick<ComponentProps<typeof AgendaItemList>, 'onJump'> {
  onRequireAuth?: RequireAuth;
  draft: ReturnType<typeof useCommentDraft>;
  onSubmit: (e: FormEvent) => void;
}

export default function AgendaDetailView({ me, onRequireAuth, detail, draft, headingRef: detailHeadingRef, onBack, onLiveBoard, onJump: jumpToTimestamp, onSubmit }: OwnProps) {
  const { selectedAgendaId, agendaDetail, detailLoading, detailErr, openAgendaDetail } = detail;

  // This view is drawn only while a meeting is selected.
  return (
    <div>
      <AgendaDetailHeader me={me} detail={detail} headingRef={detailHeadingRef} onBack={onBack} onLiveBoard={onLiveBoard} />
      {detailLoading ? (
        <LoadingSkeleton variant="table" label="Loading agenda items…" />
      ) : !agendaDetail ? (
        <LoadError message={detailErr || 'Unable to load agenda.'} onRetry={() => openAgendaDetail(selectedAgendaId!)} />
      ) : (
        <div className="stack-lg">
          <AgendaItemList agenda={agendaDetail} onJump={jumpToTimestamp} />

          <AgendaComments me={me} onRequireAuth={onRequireAuth} agendaId={selectedAgendaId!} agendaDetail={agendaDetail} draft={draft} onSubmit={onSubmit} />
        </div>
      )}
    </div>
  );
}
