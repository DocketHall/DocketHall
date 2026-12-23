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
    <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem', borderBottom: '1px solid var(--cd-slate-200)', paddingBottom: '.75rem' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', flexWrap: 'wrap' }}>
        <button
          type="button"
          className="btn sm"
          onClick={onBack}
        >
          <span aria-hidden="true">←</span> Back to All Agendas
        </button>
        <div>
          <h2 ref={detailHeadingRef} tabIndex={-1} style={{ margin: 0, fontSize: '1.15rem' }}>{agendaDetail ? agendaDetail.title : 'Agenda Details'}</h2>
          {agendaDetail && (
            <p className="muted" style={{ margin: '.15rem 0 0', fontSize: '.85rem' }}>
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
      <h3 style={{ margin: '0 0 .5rem', fontSize: '1rem' }}>Agenda Items</h3>
      {!(agendaDetail.items || []).length ? (
        <EmptyState>No agenda items listed.</EmptyState>
      ) : (
        <ul style={{ margin: 0, paddingLeft: '1.25rem', display: 'grid', gap: '.45rem' }}>
          {(agendaDetail.items || []).map((it) => (
            <li key={it.id}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '.5rem', flexWrap: 'wrap' }}>
                <div>
                  {it.section && <span className="badge" style={{ marginRight: '.4rem' }}>{it.section}</span>}
                  <strong>{it.title}</strong>
                  {it.description && <div className="muted" style={{ fontSize: '.86rem' }}>{it.description}</div>}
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
          <p style={{ color: 'var(--cd-red-700)', margin: '0 0 .5rem' }}>{detailErr || 'Unable to load agenda.'}</p>
          <button type="button" className="btn sm" onClick={() => openAgendaDetail(selectedAgendaId)}>Try Again</button>
        </div>
      ) : (
        <div style={{ display: 'grid', gap: '1rem' }}>
          <AgendaItemList agenda={agendaDetail} onJump={jumpToTimestamp} />

          <AgendaComments me={me} onRequireAuth={onRequireAuth} agendaId={selectedAgendaId} agendaDetail={agendaDetail} draft={draft} onSubmit={onSubmit} />
        </div>
      )}
    </div>
  );
}
