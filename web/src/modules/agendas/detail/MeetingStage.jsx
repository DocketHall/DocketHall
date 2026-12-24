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

export default function MeetingStage({ me = null, agenda, setAgenda, loadAll, onNavigate, activeTab, setTab }) {
  return (
    <>
      <div className="card" style={{ padding: '.65rem 1rem', marginBottom: '1rem' }}>
        <div className="between" style={{ gap: '.75rem', flexWrap: 'wrap' }}>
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
          <span className="muted" style={{ fontSize: '.84rem' }}>
            Motions, seconds, and roll-call votes captured in Live Console save directly to the meeting minutes.
          </span>
        </div>
      </div>
      {activeTab === 'live' ? (
        <LiveMeetingTab
          agenda={agenda}
          onAgendaUpdated={setAgenda}
          onSwitchTab={(t) => setTab(t)}
        />
      ) : (
        <AgendaMinutesTab me={me} agenda={agenda} onAgendaUpdated={setAgenda} onReload={loadAll} onNavigate={onNavigate} />
      )}
    </>
  );
}
