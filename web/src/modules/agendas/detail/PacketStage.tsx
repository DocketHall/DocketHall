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
import PdfComplianceButton from '../../../core/PdfComplianceButton.jsx';
import AgendaContentsTab from '../AgendaContentsTab.jsx';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import SchedulePublishing from './SchedulePublishing.jsx';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, UpdateAgenda } from '../types.js';

interface PacketStageProps {
  agenda: Agenda;
  me?: UserPayload | null;
  setAgenda: UpdateAgenda;
}

export default function PacketStage({ agenda, me = null, setAgenda }: PacketStageProps) {
  return (
    <>
      <div className="card gap-below">
        <div className="between">
          <div>
            <h2 className="flush-top gap-below-sm">Packet &amp; Publishing</h2>
            <p className="muted flush small-text">
              Review the packet order, verify PDF accessibility, and switch the agenda category to <strong>Finalized</strong> when ready to publish.
            </p>
          </div>
          <div className="actions">
            <a className="btn sm" href={`/api/agendas/${agenda.id}/packet.pdf?summary=1`} target="_blank" rel="noreferrer">Summary PDF<span className="sr-only"> (opens in new tab)</span></a>
            <a className="btn sm primary" href={`/api/agendas/${agenda.id}/packet.pdf`} target="_blank" rel="noreferrer">Full Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
            <a className="btn sm" href={`/api/agendas/${agenda.id}/packet.pdf?download=1`} target="_blank" rel="noreferrer">Download Packet<span className="sr-only"> (opens in new tab)</span></a>
            <PdfComplianceButton me={me} url={`/api/agendas/${agenda.id}/packet.pdf/compliance`} title="Packet PDF" label="Check Accessibility" className="btn sm" />
          </div>
        </div>
      </div>
      {!isAgendaFinalized(agenda) && <SchedulePublishing agenda={agenda} setAgenda={setAgenda} />}
      <AgendaContentsTab agenda={agenda} />
    </>
  );
}
