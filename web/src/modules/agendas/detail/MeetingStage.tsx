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
import AgendaMinutesTab from '../AgendaMinutesTab.jsx';
import LiveMeetingTab from '../LiveMeetingTab.jsx';
import RecordingCard from './RecordingCard.jsx';
import type { RecordingCardProps } from './RecordingCard.jsx';
import type { Agenda, UpdateAgenda } from '../types.js';

interface MeetingStageProps {
  agenda: Agenda;
  setAgenda: UpdateAgenda;
  loadAll: () => Promise<void>;
  onNavigate: (hash: string) => void;
  activeTab: string;
  setTab: (tab: string) => void;
  recording: Omit<RecordingCardProps, 'agenda'>;
}

export default function MeetingStage({ agenda, setAgenda, loadAll, onNavigate, activeTab, setTab, recording }: MeetingStageProps) {
  return (
    <>
      <div className="card boxed-pad gap-below">
        <div className="between">
          <div className="actions" role="group" aria-label="Meeting and minutes mode">
            <button
              type="button"
              aria-pressed={activeTab === 'live'}
              className={`btn sm${activeTab === 'live' ? ' primary' : ''}`}
              onClick={() => setTab('live')}
            >
              Live Clerk Console
            </button>
            <button
              type="button"
              aria-pressed={activeTab === 'minutes'}
              className={`btn sm${activeTab === 'minutes' ? ' primary' : ''}`}
              onClick={() => setTab('minutes')}
            >
              Full Minutes &amp; PDF
            </button>
          </div>
        </div>
      </div>
      {activeTab === 'live' ? (
        <LiveMeetingTab
          agenda={agenda}
          onAgendaUpdated={setAgenda}
          onSwitchTab={(t) => setTab(t)}
        />
      ) : (
        <AgendaMinutesTab agenda={agenda} onAgendaUpdated={setAgenda} onReload={loadAll} onNavigate={onNavigate} />
      )}
      <RecordingCard agenda={agenda} {...recording} />
    </>
  );
}
