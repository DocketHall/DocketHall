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

import React, { useEffect, useEffectEvent, useRef, useState } from 'react';
import LiveVotingBoardModal from './LiveVotingBoardModal.jsx';
import { rollCallRows } from './rollCall.js';
import { isAgendaFinalized } from './backlog/agendaRules.js';
import { announce } from '../../core/announce.js';
import CurrentItemCard from './live/CurrentItemCard.jsx';
import MeetingControls from './live/MeetingControls.jsx';
import SpeakerTimerCard from './live/SpeakerTimerCard.jsx';
import VotePanel from './live/VotePanel.jsx';
import useBroadcast from './live/useBroadcast.js';
import useClerkActions from './live/useClerkActions.js';
import useItemRecord from './live/useItemRecord.js';
import useRoster from './live/useRoster.js';
import FurtherMotions from './minutes/FurtherMotions.jsx';
import type { Agenda, UpdateAgenda } from './types.js';

interface LiveMeetingTabProps {
  agenda: Agenda;
  onAgendaUpdated?: UpdateAgenda;
  onSwitchTab?: (tab: string) => void;
}

export default function LiveMeetingTab({ agenda, onAgendaUpdated, onSwitchTab }: LiveMeetingTabProps) {
  const items = agenda.items || [];
  const [idx, setIdx] = useState(() => (agenda.live_board_active
    ? Math.max(0, items.findIndex((it) => it.id === agenda.live_item_id))
    : 0));
  const { roster, rosterErr, loadRoster, seated } = useRoster(agenda.body);
  const calledToOrder = /called to order/i.test(agenda.minutes_notes || '');

  // Current item minutes state
  const {
    item, activeItemId, values, changed, dirtyIds, setValues, saving, saveError, saveCurrentItem,
  } = useItemRecord({ agenda, items, idx, setIdx, onAgendaUpdated, calledToOrder, seats: seated ? roster.length : 0 });
  const rollCall = rollCallRows(values.minutes_roll_call, roster);
  const [boardOpen, setBoardOpen] = useState(false);
  const { boardErr, broadcasting, syncLiveBoard } = useBroadcast(agenda, onAgendaUpdated);

  const announcedItemRef = useRef(activeItemId);
  useEffect(() => {
    if (announcedItemRef.current === activeItemId) return;
    announcedItemRef.current = activeItemId;
    if (item) announce(`Now on item ${idx + 1} of ${items.length}: ${item.title}`);
  });
  // Toggling the broadcast sends its own update; this one follows the clerk from item to item,
  // so it reads whether the board is broadcasting without running again when that changes.
  const followItem = useEffectEvent((itemId: typeof activeItemId) => {
    if (broadcasting) void syncLiveBoard({ live_item_id: itemId });
  });
  useEffect(() => { followItem(activeItemId); }, [activeItemId, syncLiveBoard]);

  useEffect(() => {
    if (idx >= items.length && items.length > 0) {
      setIdx(items.length - 1);
    }
  }, [idx, items.length]);

  const finalized = isAgendaFinalized(agenda);
  const { working, stampMeetingEvent, toggleBroadcast, compileDraft } = useClerkActions({
    agenda, items, dirtyIds, activeItemId, broadcasting, finalized, syncLiveBoard, onAgendaUpdated, onSwitchTab,
  });

  return (
    <div id="live-meeting-pane" className="stack-lg">
      <datalist id="minutes-action-datalist">
        <option value="Approved" />
        <option value="Approved as Amended" />
        <option value="Denied" />
        <option value="Tabled" />
        <option value="Referred" />
        <option value="No Action" />
        <option value="Informational" />
      </datalist>

      {/* Top Clerk Controls + Item Stepper */}
      <MeetingControls
        items={items}
        idx={idx}
        setIdx={setIdx}
        working={working}
        broadcasting={broadcasting}
        calledToOrder={calledToOrder}
        finalized={finalized}
        boardErr={boardErr}
        stampMeetingEvent={stampMeetingEvent}
        toggleBroadcast={toggleBroadcast}
        setBoardOpen={setBoardOpen}
        compileDraft={compileDraft}
        syncLiveBoard={syncLiveBoard}
      />

      <div className="row align-top gap-below">
        {/* Left: Current Agenda Item + Speaker Timer */}
        <div className="stack-lg field-lg">
          <CurrentItemCard item={item} idx={idx} itemCount={items.length} />

          {/* Public Comment Speaker Timer */}
          <SpeakerTimerCard agendaId={agenda.id} items={items} />
        </div>

        {/* Right: Live Motion, Second & Roll-Call Vote */}
        {item && (
          <VotePanel
            values={values}
            setValues={setValues}
            roster={roster}
            rosterErr={rosterErr}
            loadRoster={loadRoster}
            rollCall={rollCall}
          attendance={agenda.minutes_attendance}
            saveError={saveError}
            saving={saving}
            saveCurrentItem={saveCurrentItem}
            hasNext={idx < items.length - 1}
            unsaved={Object.keys(changed).length > 0}
          >
            {calledToOrder && (
              <FurtherMotions key={item.id} agendaId={agenda.id} item={item} members={roster} attendance={agenda.minutes_attendance} onSaved={onAgendaUpdated} />
            )}
          </VotePanel>
        )}
      </div>
      {boardOpen && <LiveVotingBoardModal agendaId={agenda.id} onClose={() => setBoardOpen(false)} />}
    </div>
  );
}
