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


import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api, formatApiError, formatDate, formatDateOnly, formatTime12h } from '../core/api.js';
import DataTable from '../core/DataTable.jsx';
import LoadingSkeleton from '../core/LoadingSkeleton.jsx';
import EmptyState from '../core/EmptyState.jsx';
import { safeHttpUrl } from '../core/safeUrl.js';
import { loadKnownContact } from '../core/contactPrefill.js';
import { scrollBehavior } from '../core/a11y.js';
import { announce } from '../core/announce.js';
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';
import { usePageTitle } from '../core/pageTitle.js';
import RequestAccessibleVersionButton from '../core/RequestAccessibleVersionButton.jsx';
import { useViewFocus } from '../core/useViewFocus.js';
import { countFound, useResultAnnouncement } from './useResultAnnouncement.js';
import Pagination, { usePagination } from '../core/Pagination.jsx';
import LiveVotingBoardModal from './LiveVotingBoardModal.jsx';
import SpeakerSignupSection from './SpeakerSignupSection.jsx';
import { publicData, publicRequest } from '../core/publicRequest.js';

function parseTimestampSeconds(raw) {
  const s = String(raw || '').trim();
  if (!s) return 0;
  if (/^\d+$/.test(s)) return Number(s);
  const parts = s.split(':').map((p) => Number(p));
  if (parts.some((n) => Number.isNaN(n) || n < 0)) return 0;
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return 0;
}

function toEmbedUrl(raw, startSeconds = 0) {
  const url = String(raw || '').trim();
  if (!url) return null;
  const sec = Number(startSeconds) > 0 ? Math.floor(Number(startSeconds)) : 0;
  const yt = url.match(/(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([A-Za-z0-9_-]{6,})/);
  if (yt) return `https://www.youtube.com/embed/${yt[1]}${sec ? `?start=${sec}&autoplay=1` : ''}`;
  const vm = url.match(/vimeo\.com\/(?:video\/)?(\d+)/);
  if (vm) return `https://player.vimeo.com/video/${vm[1]}${sec ? `#t=${sec}s` : ''}`;
  return null;
}


const VIDEO_FILE_RE = /\.(mp4|m4v|webm|ogv)(\?[^#]*)?$/i;

/** "Read transcript" beside the player. Fetches the text unless the record already has it. */
function MediaTranscript({ media }) {
  const [text, setText] = useState(media.media_transcript || '');
  const [error, setError] = useState('');

  useEffect(() => {
    if (media.media_transcript) return undefined;
    let cancelled = false;
    api(`/api/agendas/public/${media.id}`)
      .then((d) => { if (!cancelled) setText(d?.media_transcript || ''); })
      .catch(() => { if (!cancelled) setError('The transcript could not be loaded. Close the recording and open it again.'); });
    return () => { cancelled = true; };
  }, [media.id, media.media_transcript]);

  return (
    <details className="u-margin-top-0p6rem">
      <summary className="u-cursor-pointer u-font-weight-600">Read transcript</summary>
      {error
        ? <p role="alert" className="muted">{error}</p>
        : <div className="u-white-space-pre-wrap u-max-height-360px u-overflow-auto u-margin-top-0p4rem" tabIndex={0} role="region" aria-label={`Transcript of ${media.title}`}>{text || 'Loading transcript…'}</div>}
    </details>
  );
}

export default function AgendasPublicTab({ me, onRequireAuth, initialItemId = '', onItemChange }) {
  const [activeMedia, setActiveMedia] = useState(null);
  const [mediaStartSec, setMediaStartSec] = useState(0);
  const [agendas, setAgendas] = useState([]);
  const [companionKeys, setCompanionKeys] = useState(() => new Set());
  const [updatingKeys, setUpdatingKeys] = useState(() => new Set());
  const [loading, setLoading] = useState(true);
  const [loadErr, setLoadErr] = useState('');
  const [q, setQ] = useState('');
  const [bodyFilter, setBodyFilter] = useState('');
  const [yearFilter, setYearFilter] = useState('');
  const [selectedAgendaId, setSelectedAgendaId] = useState(null);
  const [agendaDetail, setAgendaDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailErr, setDetailErr] = useState('');
  const detailRequestRef = React.useRef(0);
  const [commentItemId, setCommentItemId] = useState('');
  const [commentBody, setCommentBody] = useState('');
  const [typedCommentName, setTypedCommentName] = useState(null);
  const [commentSubmitting, setCommentSubmitting] = useState(false);
  const [commentMsg, setCommentMsg] = useState('');
  const [commentErr, setCommentErr] = useState('');
  const [liveBoardOpen, setLiveBoardOpen] = useState(false);
  const knownName = useMemo(() => loadKnownContact(me).name, [me]);
  const commentName = typedCommentName ?? (knownName.includes('@') ? '' : knownName);
  const listHeadingRef = React.useRef(null);
  // Opening focuses the heading; closing returns to the button that opened it.
  const detailHeadingRef = useViewFocus(selectedAgendaId, { fallbackRef: listHeadingRef, focusOnMount: true });
  const mediaHeadingRef = useViewFocus(activeMedia ? `${activeMedia.id}:${mediaStartSec}` : null);
  usePageTitle(selectedAgendaId ? agendaDetail?.title : null);

  const openAgendaDetail = useCallback(async (agendaId) => {
    const request = ++detailRequestRef.current;
    setSelectedAgendaId(agendaId);
    setAgendaDetail(null);
    setDetailLoading(true);
    setDetailErr('');
    setCommentItemId('');
    setCommentErr('');
    setCommentMsg('');
    window.scrollTo?.({ top: 0, behavior: scrollBehavior() });
    try {
      const d = await api(`/api/agendas/public/${agendaId}`);
      if (request === detailRequestRef.current) setAgendaDetail(d);
    } catch (e) {
      if (request === detailRequestRef.current) setDetailErr(e.message || 'Unable to load agenda items and comments.');
    } finally {
      if (request === detailRequestRef.current) setDetailLoading(false);
    }
  }, []);

  const prevInitialIdRef = React.useRef(initialItemId);
  useEffect(() => {
    const idNum = initialItemId ? Number(initialItemId) : null;
    if (idNum) {
      openAgendaDetail(idNum);
    } else if (prevInitialIdRef.current) {
      setSelectedAgendaId(null);
    }
    prevInitialIdRef.current = initialItemId;
  }, [initialItemId, openAgendaDetail]);

  function jumpToTimestamp(agendaObj, tsRaw) {
    setMediaStartSec(parseTimestampSeconds(tsRaw));
    setActiveMedia(agendaObj);
  }

  async function submitPublicComment(e) {
    e.preventDefault();
    if (!me) {
      onRequireAuth?.('/app', false, 'Sign in to submit an online public comment.');
      return;
    }
    const text = commentBody.trim();
    const publicName = commentName.trim();
    if (!text || !publicName || !selectedAgendaId || commentSubmitting) return;
    const agendaId = selectedAgendaId;
    setCommentSubmitting(true);
    setCommentErr('');
    setCommentMsg('');
    try {
      const created = await api(`/api/agendas/public/${agendaId}/comments`, {
        method: 'POST',
        body: JSON.stringify({
          agenda_item_id: commentItemId ? Number(commentItemId) : null,
          author_name: publicName,
          body: text,
        }),
      });
      setCommentBody('');
      setCommentMsg('Your public comment has been submitted.');
      announce('Your public comment has been submitted.');
      setAgendaDetail((prev) => (prev?.id === agendaId ? {
        ...prev,
        public_comments: [created, ...(prev.public_comments || [])],
      } : prev));
    } catch (err) {
      setCommentErr(err.message ? err : 'Failed to submit comment.');
    } finally {
      setCommentSubmitting(false);
    }
  }

  const loadAgendas = useCallback(async () => {
    setLoading(true);
    setLoadErr('');
    try {
      const r = await publicRequest('/api/agendas/public');
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(d, 'Agendas could not be loaded.'));
      setAgendas(d.items || []);
    } catch (e) {
      setLoadErr(e.message || 'Agendas could not be loaded.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAgendas();
    publicData('/api/pdf/public/companions?source_type=agenda_packet,agenda_minutes', { items: [] })
      .then((d) => {
        const keys = (list) => new Set((list || []).map((c) => `${c.source_type}:${c.source_id}`));
        setCompanionKeys(keys(d.items));
        setUpdatingKeys(keys(d.updating));
      })
      .catch(() => setCompanionKeys(new Set()));
  }, [loadAgendas]);

  const bodyOptions = useMemo(() => {
    const set = new Set();
    for (const a of agendas) {
      if (a.body) set.add(a.body);
    }
    return [...set].sort((a, b) => a.localeCompare(b));
  }, [agendas]);

  const yearOptions = useMemo(() => {
    const set = new Set();
    for (const a of agendas) {
      const y = (a.meeting_date || '').slice(0, 4);
      if (/^\d{4}$/.test(y)) set.add(y);
    }
    return [...set].sort((a, b) => b.localeCompare(a));
  }, [agendas]);

  const filtered = useMemo(() => {
    const ql = q.trim().toLowerCase();
    return agendas.filter((a) => {
      if (bodyFilter && a.body !== bodyFilter) return false;
      if (yearFilter && !(a.meeting_date || '').startsWith(yearFilter)) return false;
      if (ql && !`${a.title} ${a.body || ''} ${a.meeting_date || ''}`.toLowerCase().includes(ql)) return false;
      return true;
    });
  }, [agendas, q, bodyFilter, yearFilter]);
  const pg = usePagination(filtered, 25);
  useResultAnnouncement(`${q}|${bodyFilter}|${yearFilter}`, loading ? null : countFound(filtered.length, 'meeting'));

  return (
    <div className="card">
      {!selectedAgendaId && (
        <>
          <div className="u-display-flex u-justify-content-space-between u-align-items-center u-flex-wrap-wrap u-gap-10px u-margin-bottom-1rem">
            <p ref={listHeadingRef} tabIndex={-1} className="muted u-margin-0">
              Finalized meeting agendas, packets, and approved minutes.
            </p>
            <div className="u-display-flex u-gap-0p5rem u-flex-wrap-wrap u-align-items-center u-min-width-0 u-max-width-100pct">
              <select aria-label="Filter by Board" value={bodyFilter} onChange={(e) => setBodyFilter(e.target.value)} className="u-width-auto u-min-width-0 u-max-width-100pct">
                <option value="">All Boards</option>
                {bodyOptions.map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
              <select aria-label="Filter by Year" value={yearFilter} onChange={(e) => setYearFilter(e.target.value)} className="u-width-auto">
                <option value="">All Years</option>
                {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
              </select>
              <input
                aria-label="Search meetings"
                className="u-max-width-240px"
                placeholder="Search meetings…"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </div>
          </div>
          {loading ? (
            <LoadingSkeleton variant="table" label="Loading agendas…" />
          ) : loadErr ? (
            <div role="alert">
              <p className="u-color-red-700 u-margin-0-0-0p5rem">{loadErr}</p>
              <button type="button" className="btn sm" onClick={loadAgendas}>Try Again</button>
            </div>
          ) : !filtered.length ? (
            <EmptyState role="status">No finalized agendas are currently published.</EmptyState>
          ) : (
            <>
            <div role="region" tabIndex={0} aria-label="Published meeting agendas and minutes" className="u-overflow-x-auto">
            <DataTable>
              <caption className="sr-only">Published meeting agendas and minutes</caption>
              <thead>
                <tr><th scope="col">Meeting</th><th scope="col">Body</th><th scope="col">Date</th><th scope="col">Time</th><th scope="col">Items</th><th scope="col">Documents</th></tr>
              </thead>
              <tbody>
                {pg.pageItems.map((a) => (
              <tr key={a.id}>
                <td>
                  <strong>{a.title}</strong>
                  {a.amended_at && (
                    <> <span className="badge draft" title={`Amended ${formatDate(a.amended_at)}`}>Amended</span></>
                  )}
                </td>
                <td>{a.body || '—'}</td>
                <td className="u-white-space-nowrap">{formatDateOnly(a.meeting_date, '—')}</td>
                <td>{a.meeting_time ? formatTime12h(a.meeting_time) : '—'}</td>
                <td>{a.item_count}</td>
                <td>
                  <div className="actions">
                    <a className="btn sm" href={`/api/agendas/public/${a.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer">Summary<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
                    <a className="btn sm primary" href={`/api/agendas/public/${a.id}/packet.pdf`} target="_blank" rel="noreferrer">Full Packet<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
                    {companionKeys.has(`agenda_packet:${a.id}`) && (
                      <a className="btn sm" href={`/api/pdf/public/companions/agenda_packet/${a.id}`} target="_blank" rel="noreferrer">Accessible HTML<span className="sr-only"> packet for {a.title} (opens in new tab)</span></a>
                    )}
                    <a className="btn sm" href={`/api/agendas/public/${a.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer">Download<span className="sr-only"> packet for {a.title} (opens in new tab)</span></a>
                    {a.minutes_status === 'approved' && (
                      <a className="btn sm" href={`/api/agendas/public/${a.id}/minutes.pdf`} target="_blank" rel="noreferrer">Minutes<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
                    )}
                    {companionKeys.has(`agenda_minutes:${a.id}`) && (
                      <a className="btn sm" href={`/api/pdf/public/companions/agenda_minutes/${a.id}`} target="_blank" rel="noreferrer">Accessible HTML (Minutes)<span className="sr-only"> for {a.title} (opens in new tab)</span></a>
                    )}
                    {(updatingKeys.has(`agenda_packet:${a.id}`) || updatingKeys.has(`agenda_minutes:${a.id}`)) && (
                      <span className="muted u-font-size-0p82rem">Accessible version being updated</span>
                    )}
                    {a.media_url && (
                      <button
                        type="button"
                        className="btn sm"
                        aria-expanded={activeMedia?.id === a.id}
                        aria-label={`${a.media_type === 'audio' ? 'Listen Audio' : 'Watch Video'} for ${a.title}`}
                        onClick={() => {
                          setMediaStartSec(0);
                          setActiveMedia(activeMedia?.id === a.id ? null : a);
                        }}
                      >
                        {a.media_type === 'audio' ? 'Listen Audio' : 'Watch Video'}
                      </button>
                    )}
                    <RequestAccessibleVersionButton
                      documentTitle={`${a.title}${a.meeting_date ? ` (${a.meeting_date})` : ''} meeting documents`}
                      documentUrl={`/agendas/${a.id}`}
                      sourceType="agenda_packet"
                      sourceId={a.id}
                    />
                    <button
                      type="button"
                      className="btn sm"
                      aria-label={`${selectedAgendaId === a.id ? 'Hide Items' : 'Items & Comments'} for ${a.title}`}
                      onClick={() => {
                        if (selectedAgendaId === a.id) {
                          setSelectedAgendaId(null);
                          onItemChange?.('');
                        } else {
                          openAgendaDetail(a.id);
                          onItemChange?.(String(a.id));
                        }
                      }}
                    >
                      {selectedAgendaId === a.id ? 'Hide Items' : 'Items & Comments'}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
            </div>
        <Pagination
          page={pg.page}
          totalPages={pg.totalPages}
          totalItems={pg.totalItems}
          pageSize={pg.pageSize}
          onPageChange={pg.setPage}
          onPageSizeChange={pg.setPageSize}
        />
        </>
          )}
        </>
      )}

      {activeMedia && (
        <div className="u-margin-top-1rem u-padding-0p85rem u-border-1px-solid-slate-300 u-border-radius-8px u-background-slate-50">
          <div className="between u-margin-bottom-0p6rem u-flex-wrap-wrap u-gap-0p5rem">
            <h2 ref={mediaHeadingRef} tabIndex={-1} className="u-margin-0 u-font-size-1rem">{activeMedia.title} — Meeting Recording</h2>
            <div className="actions">
              <a className="btn sm" href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">Open in New Tab<span className="sr-only"> (opens in new tab)</span></a>
              <button type="button" className="btn sm" onClick={() => setActiveMedia(null)}>Close</button>
            </div>
          </div>
          {activeMedia.media_type === 'audio' ? (() => {
            const safeAudioUrl = safeHttpUrl(activeMedia.media_url);
            return safeAudioUrl ? (
              <audio controls className="u-width-100pct" src={safeAudioUrl} />
            ) : (
              <p className="muted u-margin-0">
                Unsupported audio recording URL.
              </p>
            );
          })() : (() => {
            const embed = toEmbedUrl(activeMedia.media_url, mediaStartSec);
            const videoFile = safeHttpUrl(activeMedia.media_url);
            if (!embed && videoFile && VIDEO_FILE_RE.test(videoFile)) {
              const src = mediaStartSec ? `${videoFile}#t=${mediaStartSec}` : videoFile;
              return (
                <video key={src} controls preload="metadata" className="u-width-100pct u-border-radius-6px" src={src}>
                  {activeMedia.has_captions && (
                    <track default kind="captions" srcLang="en" label="English captions" src={`/api/agendas/public/${activeMedia.id}/captions.vtt`} />
                  )}
                </video>
              );
            }
            return embed ? (
              <div className="u-position-relative u-padding-bottom-56p25pct u-height-0 u-overflow-hidden u-border-radius-6px">
                <iframe
                  key={embed}
                  title={activeMedia.title}
                  src={embed}
                  className="u-position-absolute u-top-0 u-left-0 u-width-100pct u-height-100pct u-border-0"
                  allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                  referrerPolicy="strict-origin-when-cross-origin"
                  sandbox="allow-scripts allow-same-origin allow-presentation"
                  allowFullScreen
                />
              </div>
            ) : (
              <p className="muted u-margin-0">
                External recording link: <a href={safeHttpUrl(activeMedia.media_url) || '#'} target="_blank" rel="noreferrer">{activeMedia.media_url}<span className="sr-only"> (opens in new tab)</span></a>
              </p>
            );
          })()}
          {activeMedia.has_captions && (
            <p className="u-margin-0p5rem-0-0">
              <a href={`/api/agendas/public/${activeMedia.id}/captions.vtt`} download={`meeting-${activeMedia.id}-captions.vtt`}>Download caption file</a>
            </p>
          )}
          {activeMedia.has_transcript && <MediaTranscript key={activeMedia.id} media={activeMedia} />}
        </div>
      )}

      {selectedAgendaId && (
        <div>
          <div className="between u-margin-bottom-0p85rem u-flex-wrap-wrap u-gap-0p5rem u-border-bottom-1px-solid-slate-200 u-padding-bottom-0p75rem">
            <div className="u-display-flex u-align-items-center u-gap-0p65rem u-flex-wrap-wrap">
              <button
                type="button"
                className="btn sm"
                onClick={() => {
                  setSelectedAgendaId(null);
                  onItemChange?.('');
                }}
              >
                <span aria-hidden="true">←</span> Back to All Agendas
              </button>
              <div>
                <h2 ref={detailHeadingRef} tabIndex={-1} className="u-margin-0 u-font-size-1p15rem">{agendaDetail ? agendaDetail.title : 'Agenda Details'}</h2>
                {agendaDetail && (
                  <p className="muted u-margin-0p15rem-0-0 u-font-size-0p85rem">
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
              <button type="button" className="btn sm primary" onClick={() => setLiveBoardOpen(true)}>
                Live Voting Board
              </button>
            </div>
          </div>
          {detailLoading ? (
            <LoadingSkeleton variant="table" label="Loading agenda items…" />
          ) : !agendaDetail ? (
            <div role="alert">
              <p className="u-color-red-700 u-margin-0-0-0p5rem">{detailErr || 'Unable to load agenda.'}</p>
              <button type="button" className="btn sm" onClick={() => openAgendaDetail(selectedAgendaId)}>Try Again</button>
            </div>
          ) : (
            <div className="u-display-grid u-gap-1rem">
              <div>
                <h3 className="u-margin-0-0-0p5rem u-font-size-1rem">Agenda Items</h3>
                {!(agendaDetail.items || []).length ? (
                  <EmptyState>No agenda items listed.</EmptyState>
                ) : (
                  <ul className="u-margin-0 u-padding-left-1p25rem u-display-grid u-gap-0p45rem">
                    {(agendaDetail.items || []).map((it) => (
                      <li key={it.id}>
                        <div className="u-display-flex u-justify-content-space-between u-align-items-center u-gap-0p5rem u-flex-wrap-wrap">
                          <div>
                            {it.section && <span className="badge u-margin-right-0p4rem">{it.section}</span>}
                            <strong>{it.title}</strong>
                            {it.description && <div className="muted u-font-size-0p86rem">{it.description}</div>}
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

              <div className="u-border-top-1px-solid-slate-200 u-padding-top-0p85rem">
                <h3 className="u-margin-0-0-0p5rem u-font-size-1rem">
                  Online Public Comments ({(agendaDetail.public_comments || []).length})
                </h3>
                {!(agendaDetail.public_comments || []).length ? (
                  <p className="muted u-margin-0-0-0p75rem">No public comments submitted yet.</p>
                ) : (
                  <div className="u-display-grid u-gap-0p5rem u-margin-bottom-0p85rem">
                    {(agendaDetail.public_comments || []).map((c) => (
                      <div key={c.id} className="u-padding-0p6rem-0p75rem u-border-1px-solid-slate-200 u-border-radius-6px u-background-slate-50">
                        <div className="between u-font-size-0p82rem u-margin-bottom-0p25rem u-gap-0p5rem u-flex-wrap-wrap">
                          <strong>{c.author_name || 'Resident'}</strong>
                          <span className="muted">
                            {c.item_title ? `Re: ${c.item_title} · ` : ''}
                            {formatDate(c.created_at)}
                          </span>
                        </div>
                        <div className="u-white-space-pre-wrap u-font-size-0p92rem">{c.body}</div>
                      </div>
                    ))}
                  </div>
                )}

                {!me ? (
                  <div className="u-display-flex u-align-items-center u-gap-0p75rem u-flex-wrap-wrap">
                    <span className="muted u-font-size-0p9rem">Sign in as a verified resident to submit an online public comment.</span>
                    <button
                      type="button"
                      className="btn sm primary"
                      onClick={() => onRequireAuth?.('/app', false, 'Sign in to submit an online public comment.')}
                    >
                      Sign In to Comment
                    </button>
                  </div>
                ) : (
                  <form onSubmit={submitPublicComment} className="u-display-grid u-gap-0p5rem">
                    <div className="u-display-flex u-gap-0p5rem u-flex-wrap-wrap u-align-items-center">
                      <label htmlFor="public-comment-item" className="muted u-font-size-0p86rem">Agenda Item:</label>
                      <select
                        id="public-comment-item"
                        value={commentItemId}
                        onChange={(e) => setCommentItemId(e.target.value)}
                        className="u-width-auto u-max-width-100pct"
                      >
                        <option value="">General Meeting Comment</option>
                        {(agendaDetail.items || []).map((it) => (
                          <option key={it.id} value={it.id}>{it.title}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label htmlFor="public-comment-name" className="u-font-size-0p86rem">Name shown publicly</label>
                      <input
                        id="public-comment-name"
                        type="text"
                        autoComplete="name"
                        maxLength={80}
                        value={commentName}
                        onChange={(e) => setTypedCommentName(e.target.value)}
                        aria-describedby="public-comment-name-help"
                        required
                      />
                      <div id="public-comment-name-help" className="muted u-font-size-0p82rem">
                        Everyone can see this name beside your comment. Your email address is never shown. City staff can see which account posted it.
                      </div>
                    </div>
                    <textarea
                      rows={3}
                      aria-label="Public comment for the record"
                      placeholder="Write your public comment for the record…"
                      value={commentBody}
                      onChange={(e) => setCommentBody(e.target.value)}
                      required
                    />
                    <FormError error={commentErr} />
                    {commentMsg && <div className="u-color-green-700 u-font-size-0p86rem">{commentMsg}</div>}
                    <div>
                      <BusyButton type="submit" className="btn sm primary" busy={commentSubmitting} disabled={!commentName.trim()}>
                        {commentSubmitting ? 'Submitting…' : 'Submit Public Comment'}
                      </BusyButton>
                    </div>
                  </form>
                )}
                <SpeakerSignupSection agendaId={selectedAgendaId} items={agendaDetail.items || []} />
              </div>
            </div>
          )}
        </div>
      )}
      <LiveVotingBoardModal agendaId={selectedAgendaId} open={liveBoardOpen} onClose={() => setLiveBoardOpen(false)} />
    </div>
  );
}

