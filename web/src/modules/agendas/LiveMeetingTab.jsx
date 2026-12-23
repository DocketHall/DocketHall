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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import LiveVotingBoardModal from '../../public/LiveVotingBoardModal.jsx';
import LoadError from '../../core/LoadError.jsx';
import SpeakerQueuePanel from './SpeakerQueuePanel.jsx';
import { itemMinutes, rollCallRows, trimmed, voteChange } from './rollCall.js';
import { useRecordEdits } from './useRecordEdits.js';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import { holdFocus } from '../../core/holdFocus.js';

function formatClock(sec) {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

export default function LiveMeetingTab({ agenda, onAgendaUpdated, onSwitchTab }) {
  const items = agenda.items || [];
  const [idx, setIdx] = useState(() => (agenda.live_board_active
    ? Math.max(0, items.findIndex((it) => it.id === agenda.live_item_id))
    : 0));
  const [roster, setRoster] = useState([]);
  const [rosterErr, setRosterErr] = useState('');

  // Speaker timer state
  const [durationSec, setDurationSec] = useState(180);
  const [remainingSec, setRemainingSec] = useState(180);
  const [timerRunning, setTimerRunning] = useState(false);
  const [speakerName, setSpeakerName] = useState('');

  // Current item minutes state
  const item = items[idx] || null;
  const { values, changed, dirtyIds, setValues, markSaved } = useRecordEdits(item?.id ?? 'none', itemMinutes(item));
  const rollCall = rollCallRows(values.minutes_roll_call, roster);
  const [saving, setSaving] = useState(false);
  const [working, setWorking] = useState(false);
  const [boardErr, setBoardErr] = useState(null);
  const [boardOpen, setBoardOpen] = useState(false);
  const [broadcasting, setBroadcasting] = useState(Boolean(agenda.live_board_active));
  const showToast = useToast();

  const syncLiveBoard = useCallback(async (patch) => {
    try {
      const live = await api(`/api/agendas/${agenda.id}/live-board`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });
      setBoardErr(null);
      if ('live_board_active' in patch) setBroadcasting(patch.live_board_active);
      // Kept on the agenda so the broadcast is still known after switching tabs.
      onAgendaUpdated?.((cur) => ({ ...cur, ...patch, ...live, id: cur.id }));
      return true;
    } catch (err) {
      setBoardErr({ message: err.message || 'The public voting board could not be updated.', patch });
      return false;
    }
  }, [agenda.id, onAgendaUpdated]);

  const activeItemId = item?.id ?? null;
  const announcedItemRef = useRef(activeItemId);
  useEffect(() => {
    if (announcedItemRef.current === activeItemId) return;
    announcedItemRef.current = activeItemId;
    if (item) announce(`Now on item ${idx + 1} of ${items.length}: ${item.title}`);
  });
  useEffect(() => {
    if (timerRunning && remainingSec === 30) announce('30 seconds remaining', { assertive: true });
  }, [timerRunning, remainingSec]);
  useEffect(() => {
    if (broadcasting) syncLiveBoard({ live_item_id: activeItemId });
  // Toggling the broadcast sends its own update; this one follows the clerk from item to item.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeItemId, syncLiveBoard]);

  const loadRoster = useCallback(() => {
    setRosterErr('');
    api('/api/agendas/council-members')
      .then((d) => setRoster(d.members || []))
      .catch((err) => setRosterErr(err.message || 'The council roster could not be loaded.'));
  }, []);
  useEffect(() => { loadRoster(); }, [loadRoster]);

  useEffect(() => {
    if (idx >= items.length && items.length > 0) {
      setIdx(items.length - 1);
    }
  }, [idx, items.length]);

  useEffect(() => {
    if (!timerRunning) return undefined;
    const t = setInterval(() => {
      setRemainingSec((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => clearInterval(t);
  }, [timerRunning]);

  useEffect(() => {
    if (timerRunning && remainingSec <= 0) {
      setTimerRunning(false);
    }
  }, [timerRunning, remainingSec]);

  const setDurationPreset = (secs) => {
    setTimerRunning(false);
    setDurationSec(secs);
    setRemainingSec(secs);
  };

  const saveCurrentItem = async (advanceNext = false) => {
    if (!item) return;
    const next = () => { if (advanceNext && idx < items.length - 1) setIdx(idx + 1); };
    if (!Object.keys(changed).length) {
      if (!advanceNext) showToast('No changes to save', 'ok');
      next();
      return;
    }
    // "Save & Next Item" is removed on the last item.
    const restore = holdFocus();
    setSaving(true);
    try {
      const updated = await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify(trimmed(changed)),
      });
      onAgendaUpdated?.(updated);
      markSaved(changed);
      showToast(`Saved vote/action for Item ${item.position}`, 'ok');
      next();
      restore();
    } catch (err) {
      showToast(err.message || 'Save failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  const stampMeetingEvent = async (label) => {
    const stamp = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    const line = `${label} at ${stamp}.`;
    const cur = (agenda.minutes_notes || '').trim();
    setWorking(true);
    try {
      const updated = await api(`/api/agendas/${agenda.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ minutes_notes: cur ? `${cur}\n${line}` : line }),
      });
      onAgendaUpdated?.(updated);
      showToast(line, 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to record timestamp', 'error');
    } finally {
      setWorking(false);
    }
  };

  const toggleBroadcast = async () => {
    const next = !broadcasting;
    setWorking(true);
    if (await syncLiveBoard({ live_item_id: activeItemId, live_board_active: next })) {
      showToast(next ? 'Live Voting Board is broadcasting' : 'Live Voting Board paused', 'ok');
    }
    setWorking(false);
  };

  const compileDraft = async () => {
    const unsaved = items.filter((it) => dirtyIds.includes(String(it.id))).map((it) => it.position);
    if (unsaved.length && !(await confirmAction({
      message: `Item(s) ${unsaved.join(', ')} have unsaved votes or notes that will not be in the draft and will be lost when you leave this page. Continue?`,
      confirmLabel: 'Continue Without Saving',
    }))) return;
    const restore = holdFocus();
    setWorking(true);
    try {
      const updated = await api(`/api/agendas/${agenda.id}/generate-minutes-draft`, { method: 'POST' });
      onAgendaUpdated?.(updated);
      showToast('Generated draft minutes from live votes', 'ok');
      onSwitchTab?.('minutes');
      restore();
    } catch (err) {
      showToast(err.message || 'Could not generate the draft minutes', 'error');
    } finally {
      setWorking(false);
    }
  };

  return (
    <div id="live-meeting-pane" className="u-display-flex u-flex-direction-column u-gap-1rem">
      <datalist id="live-action-datalist">
        <option value="Approved" />
        <option value="Approved as Amended" />
        <option value="Denied" />
        <option value="Tabled" />
        <option value="Referred" />
        <option value="No Action" />
        <option value="Informational" />
      </datalist>

      {/* Top Clerk Controls + Item Stepper */}
      <div className="card u-margin-bottom-0">
        <div className="between u-gap-0p75rem u-flex-wrap-wrap">
          <div className="u-display-flex u-align-items-center u-gap-0p5rem u-flex-wrap-wrap">
            <BusyButton type="button" className="btn sm" unavailable={idx <= 0} onClick={() => setIdx((i) => Math.max(0, i - 1))}>
              &larr; Prev Item
            </BusyButton>
            <select
              aria-label="Jump to agenda item"
              value={idx}
              onChange={(e) => setIdx(Number(e.target.value))}
              className="u-width-auto u-max-width-320px"
            >
              {items.map((it, i) => (
                <option key={it.id} value={i}>
                  {it.position}. {it.title}
                </option>
              ))}
            </select>
            <BusyButton type="button" className="btn sm" unavailable={idx >= items.length - 1} onClick={() => setIdx((i) => Math.min(items.length - 1, i + 1))}>
              Next Item &rarr;
            </BusyButton>
          </div>
          <div className="actions">
            <BusyButton type="button" className="btn sm" busy={working} onClick={() => stampMeetingEvent('Meeting called to order')}>
              Call to Order
            </BusyButton>
            <BusyButton type="button" className="btn sm" busy={working} onClick={() => stampMeetingEvent('Meeting adjourned')}>
              Adjourn
            </BusyButton>
            <BusyButton
              type="button"
              className={`btn sm${broadcasting ? ' active' : ''}`}
              aria-pressed={broadcasting}
              busy={working}
              onClick={toggleBroadcast}
            >
              {broadcasting ? '● Live Board On' : 'Broadcast Board'}
            </BusyButton>
            <button type="button" className="btn sm" onClick={() => setBoardOpen(true)}>
              Open Voting Board
            </button>
            <BusyButton
              type="button"
              className="btn sm primary"
              busy={working}
              onClick={compileDraft}
            >
              Compile Draft Minutes
            </BusyButton>
          </div>
        </div>
        {boardErr && (
          <LoadError message={`Live Voting Board: ${boardErr.message}`} onRetry={() => syncLiveBoard(boardErr.patch)} />
        )}
      </div>

      <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-min-100pct-320px-1fr u-gap-1rem u-align-items-start">
        {/* Left: Current Agenda Item + Speaker Timer */}
        <div className="u-display-flex u-flex-direction-column u-gap-1rem">
          <div className="card u-margin-bottom-0">
            {!item ? (
              <EmptyState>No agenda items yet. Add items in Edit Items &amp; Documents.</EmptyState>
            ) : (
              <>
                <div className="between u-margin-bottom-0p4rem u-flex-wrap-wrap u-gap-0p4rem">
                  <span className="badge neutral">{item.section || 'Agenda Item'}</span>
                  <span className="muted u-font-size-0p84rem">Item {idx + 1} of {items.length}</span>
                </div>
                <h2 className="u-margin-0-0-0p5rem">{item.position}. {item.title}</h2>
                {item.presenter && <p className="u-margin-0-0-0p35rem"><strong>Presenter:</strong> {item.presenter}</p>}
                {item.recommended_motion && (
                  <p style={{ margin: '0 0 .35rem', background: 'var(--c-slate-50)', padding: '.5rem .65rem', borderRadius: 6, border: '1px solid var(--c-slate-200)' }}>
                    <strong>Recommended Motion:</strong> {item.recommended_motion}
                  </p>
                )}
                {item.fiscal_impact && <p className="u-margin-0-0-0p35rem"><strong>Fiscal Impact:</strong> {item.fiscal_impact}</p>}
                {item.description && <p className="muted u-margin-0p4rem-0-0 u-white-space-pre-wrap">{item.description}</p>}
                {(item.documents || []).length > 0 && (
                  <div className="u-margin-top-0p65rem u-padding-top-0p55rem u-border-top-1px-solid-slate-200">
                    <strong className="u-font-size-0p85rem">Attachments ({item.documents.length}):</strong>
                    <ul className="u-margin-0p3rem-0-0 u-padding-left-1p15rem u-font-size-0p86rem">
                      {item.documents.map((d) => (
                        <li key={d.id}>{d.title} <span className="muted">[{d.doc_type}]</span></li>
                      ))}
                    </ul>
                  </div>
                )}
              </>
            )}
          </div>

          {/* Public Comment Speaker Timer */}
          <div className="card u-margin-bottom-0">
            <div className="between u-margin-bottom-0p6rem u-flex-wrap-wrap u-gap-0p4rem">
              <h3 className="u-margin-0">Public Comment Speaker Timer</h3>
              <div className="u-display-flex u-gap-0p3rem">
                {[120, 180, 300].map((s) => (
                  <button
                    key={s}
                    type="button"
                    aria-pressed={durationSec === s}
                    className={`btn sm${durationSec === s ? ' active' : ''}`}
                    onClick={() => setDurationPreset(s)}
                  >
                    {s / 60}m
                  </button>
                ))}
              </div>
            </div>
            <div className="row u-align-items-center u-gap-0p75rem u-flex-wrap-wrap">
              <div
                className="u-font-size-2rem u-font-weight-700 u-font-variant-numeric-tabular-nums u-padding-0p35rem-0p85rem u-border-radius-8px" style={{ background: remainingSec === 0 ? 'var(--c-red-100)' : (remainingSec <= 30 ? 'var(--c-amber-100)' : 'var(--c-slate-100)'), color: remainingSec === 0 ? 'var(--c-red-700)' : (remainingSec <= 30 ? 'var(--c-amber-800)' : 'var(--c-slate-900)') }}
              >
                {formatClock(remainingSec)}
              </div>
              <span className="sr-only" role="status" aria-live="assertive">
                {remainingSec === 0 ? 'Speaker time expired' : ''}
              </span>
              <input aria-label="Speaker name (optional)"
                placeholder="Speaker name (optional)"
                value={speakerName}
                onChange={(e) => setSpeakerName(e.target.value)}
                className="u-flex-1 u-min-width-160px"
              />
              <div className="actions">
                <button
                  type="button"
                  className="btn sm primary"
                  onClick={() => {
                    if (remainingSec === 0) setRemainingSec(durationSec);
                    setTimerRunning((v) => !v);
                  }}
                >
                  {timerRunning ? 'Pause' : 'Start'}
                </button>
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => {
                    setTimerRunning(false);
                    setRemainingSec(durationSec);
                  }}
                >
                  Reset
                </button>
              </div>
            </div>
            <SpeakerQueuePanel
              agendaId={agenda.id}
              items={items}
              onCallSpeaker={(sp) => {
                setSpeakerName(sp.speaker_name);
                const sec = sp.speaking_seconds || 180;
                setDurationSec(sec);
                setRemainingSec(sec);
                setTimerRunning(true);
                announce(`Now speaking: ${sp.speaker_name}`);
              }}
            />
          </div>
        </div>

        {/* Right: Live Motion, Second & Roll-Call Vote */}
        {item && (
          <div className="card u-margin-bottom-0">
            <h3 className="u-margin-top-0">Live Motion &amp; Roll-Call Vote</h3>
            <div className="row u-margin-bottom-0p6rem">
              <div className="field u-flex-1 u-min-width-150px">
                <label htmlFor="livemeetingtab-action-outcome">Action / Outcome</label>
                <input id="livemeetingtab-action-outcome" list="live-action-datalist" placeholder="e.g. Approved" value={values.minutes_action} onChange={(e) => setValues({ minutes_action: e.target.value })} />
              </div>
              <div className="field u-flex-1 u-min-width-140px">
                <label htmlFor="livemeetingtab-vote-tally">Vote Tally</label>
                <input id="livemeetingtab-vote-tally" placeholder="e.g. 5-0" value={values.minutes_vote} onChange={(e) => setValues({ minutes_vote: e.target.value })} />
              </div>
            </div>
            <div className="row u-margin-bottom-0p6rem">
              <div className="field u-flex-1 u-min-width-150px">
                <label htmlFor="livemeetingtab-motion-by">Motion By</label>
                <input id="livemeetingtab-motion-by"
                  list="live-roster-datalist"
                  placeholder="Councilmember…"
                  value={values.minutes_motion_by}
                  onChange={(e) => setValues({ minutes_motion_by: e.target.value })}
                />
              </div>
              <div className="field u-flex-1 u-min-width-150px">
                <label htmlFor="livemeetingtab-second-by">Second By</label>
                <input id="livemeetingtab-second-by"
                  list="live-roster-datalist"
                  placeholder="Councilmember…"
                  value={values.minutes_second_by}
                  onChange={(e) => setValues({ minutes_second_by: e.target.value })}
                />
              </div>
              <datalist id="live-roster-datalist">
                {roster.map((m) => <option key={m} value={m} />)}
              </datalist>
            </div>

            {rosterErr && <LoadError message={`Council roster: ${rosterErr}`} onRetry={loadRoster} />}
            {rollCall.length > 0 && (
              <div className="u-margin-bottom-0p65rem">
                <div className="u-font-weight-600 u-font-size-0p86rem u-margin-bottom-0p35rem">Roll-Call Vote</div>
                <div className="u-display-grid u-gap-0p35rem">
                  {rollCall.map((rc) => (
                    <div key={rc.member} className="between u-padding-0p3rem-0p5rem u-border-1px-solid-slate-200 u-border-radius-6px u-gap-0p4rem">
                      <strong className="u-font-size-0p88rem">{rc.member}</strong>
                      <div className="u-display-flex u-gap-0p25rem">
                        {['aye', 'nay', 'abstain', 'absent'].map((vk) => (
                          <button
                            key={vk}
                            type="button"
                            aria-pressed={rc.vote === vk}
                            aria-label={`${rc.member}: vote ${vk}`}
                            className={`btn sm${rc.vote === vk ? ' primary' : ''} u-text-transform-capitalize u-padding-0p25rem-0p5rem u-font-size-0p78rem u-min-height-24px u-min-width-24px`}
                            onClick={() => setValues(voteChange(values, rollCall, rc.member, vk))}
                          >
                            {vk}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="field u-margin-bottom-0p7rem">
              <label htmlFor="livemeetingtab-item-discussion-minutes-note">Item Discussion / Minutes Notes</label>
              <textarea id="livemeetingtab-item-discussion-minutes-note" rows={2} value={values.minutes_notes} onChange={(e) => setValues({ minutes_notes: e.target.value })} placeholder="Notes for this item…" />
            </div>

            <div className="actions">
              <BusyButton type="button" className="btn primary" busy={saving} onClick={() => saveCurrentItem(false)}>
                {saving ? 'Saving…' : 'Save Vote & Action'}
              </BusyButton>
              {idx < items.length - 1 && (
                <BusyButton type="button" className="btn" busy={saving} onClick={() => saveCurrentItem(true)}>
                  Save &amp; Next Item &rarr;
                </BusyButton>
              )}
              {Object.keys(changed).length > 0 && <span className="muted u-font-size-0p84rem">Unsaved changes</span>}
            </div>
          </div>
        )}
      </div>
      <LiveVotingBoardModal agendaId={agenda.id} open={boardOpen} onClose={() => setBoardOpen(false)} />
    </div>
  );
}
