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

import React, { useState } from 'react';
import { useWatch } from 'react-hook-form';
import LoadError from '../../core/LoadError.jsx';
import AttendanceCard from './minutes/AttendanceCard.jsx';
import ItemMinutesCard from './minutes/ItemMinutesCard.jsx';
import SharedVoteDialog from './minutes/SharedVoteDialog.jsx';
import OrdinanceHistory from './minutes/OrdinanceHistory.jsx';
import useRoster from './live/useRoster.js';
import useMinutesForm from './minutes/useMinutesForm.js';
import useOrdinanceHistory from './minutes/useOrdinanceHistory.js';
import type { Agenda, UpdateAgenda } from './types.js';

interface AgendaMinutesTabProps {
  agenda: Agenda;
  onAgendaUpdated?: UpdateAgenda;
  onNavigate?: (hash: string) => void;
}

export default function AgendaMinutesTab({ agenda, onAgendaUpdated, onNavigate }: AgendaMinutesTabProps) {
  const minutes = useMinutesForm(agenda, onAgendaUpdated);
  const attendance = useWatch({ control: minutes.form.control, name: 'minutes_attendance' });
  const { roster, rosterErr, loadRoster } = useRoster(agenda.body);
  const history = useOrdinanceHistory();
  const items = agenda.items || [];
  const [votingOn, setVotingOn] = useState<string | null>(null);
  const undecided = (section: string) => items.filter((item) => (
    (item.section || '').trim() === section && !item.minutes_action && !item.minutes_vote && !item.minutes_roll_call?.length
  ));
  const mayShareVote = (section: string) => /consent/i.test(section) && agenda.minutes_status !== 'approved' && undecided(section).length > 1;
  let lastSec: string | null = null;

  return (
    <div id="agenda-minutes-pane">
      <datalist id="minutes-action-datalist">
        <option value="Approved" />
        <option value="Approved as Amended" />
        <option value="Denied" />
        <option value="Tabled" />
        <option value="Referred" />
        <option value="No Action" />
        <option value="Informational" />
      </datalist>

      <AttendanceCard agenda={agenda} {...minutes} members={roster} history={history} onNavigate={onNavigate} />

      {history.showOrdinances && (
        <OrdinanceHistory
          ordinancesErr={history.ordinancesErr}
          ordinances={history.ordinances}
          loadOrdinances={history.loadOrdinances}
        />
      )}

      {rosterErr && <LoadError message={`Council roster: ${rosterErr}`} onRetry={loadRoster} />}
      {!items.length ? (
        <div className="card muted">No agenda items yet.</div>
      ) : items.map(item => {
        const sec = (item.section || '').trim();
        const showSec = sec && sec !== lastSec;
        lastSec = sec;
        return (
          <React.Fragment key={item.id}>
            {showSec && (
              <div className="between wraps-head gap-between">
                <div className="kicker text-link"><h2 className="plain-heading">{sec}</h2></div>
                {mayShareVote(sec) && <button type="button" className="btn sm" onClick={() => setVotingOn(sec)}>Record One Vote for These Items</button>}
              </div>
            )}
            <ItemMinutesCard agendaId={agenda.id} item={item} rosterMembers={roster} attendance={attendance} locked={agenda.minutes_status === 'approved'} onSaved={onAgendaUpdated} />
          </React.Fragment>
        );
      })}
      {votingOn !== null && (
        <SharedVoteDialog
          agendaId={agenda.id} section={votingOn} items={undecided(votingOn)} members={roster} attendance={attendance}
          onSaved={onAgendaUpdated} onClose={() => setVotingOn(null)}
        />
      )}
    </div>
  );
}
