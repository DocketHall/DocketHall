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
import { formatDateOnly } from '../../../core/api.js';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import RequestAccessibleVersionButton from '../../../core/RequestAccessibleVersionButton.jsx';
import AgendaComments from './AgendaComments.jsx';

function AgendaDetailHeader({ detail, headingRef: detailHeadingRef, onBack, onLiveBoard }) {
  const { agendaDetail, selectedAgendaId } = detail;

  return (
    <div className="between u-mb-85 u-wrap-wrap u-gap-50 u-border-bottom-1px-solid-slate-200 u-pb-75">
      <div className="u-display-flex u-items-center u-gap-65 u-wrap-wrap">
        <button
          type="button"
          className="btn sm"
          onClick={onBack}
        >
          <span aria-hidden="true">←</span> Back to All Agendas
        </button>
        <div>
          <h2 ref={detailHeadingRef} tabIndex={-1} className="u-m-0 u-fs-115">{agendaDetail ? agendaDetail.title : 'Agenda Details'}</h2>
          {agendaDetail && (
            <p className="muted u-m-p15rem-0-0 u-fs-85">
              {agendaDetail.body || 'Meeting'}{agendaDetail.meeting_date ? ` · ${formatDateOnly(agendaDetail.meeting_date)}` : ''}
            </p>
          )}
        </div>
      </div>
      <div className="actions">
        {agendaDetail && (
          <RequestAccessibleVersionButton
            documentTitle={`${agendaDetail.title} meeting documents`}
            documentUrl={`/agendas/${selectedAgendaId}`}
            sourceType="agenda_packet"
            sourceId={selectedAgendaId}
          />
        )}
        <button type="button" className="btn sm primary" onClick={onLiveBoard}>
          Live Voting Board
        </button>
      </div>
    </div>
  );
}

function AgendaItemList({ agenda: agendaDetail, onJump: jumpToTimestamp }) {
  return (
    <div>
      <h3 className="u-m-0-0-p5rem u-fs-100">Agenda Items</h3>
      {!(agendaDetail.items || []).length ? (
        <EmptyState>No agenda items listed.</EmptyState>
      ) : (
        <ul className="u-m-0 u-pl-125 u-display-grid u-gap-45">
          {(agendaDetail.items || []).map((it) => (
            <li key={it.id}>
              <div className="u-display-flex u-justify-space-between u-items-center u-gap-50 u-wrap-wrap">
                <div>
                  {it.section && <span className="badge u-mr-40">{it.section}</span>}
                  <strong>{it.title}</strong>
                  {it.description && <div className="muted u-fs-86">{it.description}</div>}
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

export default function AgendaDetailView({ me, onRequireAuth, detail, draft, headingRef: detailHeadingRef, onBack, onLiveBoard, onJump: jumpToTimestamp, onSubmit }) {
  const { selectedAgendaId, agendaDetail, detailLoading, detailErr, openAgendaDetail } = detail;

  return (
    <div>
      <AgendaDetailHeader detail={detail} headingRef={detailHeadingRef} onBack={onBack} onLiveBoard={onLiveBoard} />
      {detailLoading ? (
        <LoadingSkeleton variant="table" label="Loading agenda items…" />
      ) : !agendaDetail ? (
        <div role="alert">
          <p className="u-text-red-700 u-m-0-0-p5rem">{detailErr || 'Unable to load agenda.'}</p>
          <button type="button" className="btn sm" onClick={() => openAgendaDetail(selectedAgendaId)}>Try Again</button>
        </div>
      ) : (
        <div className="u-display-grid u-gap-100">
          <AgendaItemList agenda={agendaDetail} onJump={jumpToTimestamp} />

          <AgendaComments me={me} onRequireAuth={onRequireAuth} agendaId={selectedAgendaId} agendaDetail={agendaDetail} draft={draft} onSubmit={onSubmit} />
        </div>
      )}
    </div>
  );
}
