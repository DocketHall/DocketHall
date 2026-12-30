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
import MoreDetails from '../MoreDetails.jsx';
import { isAgendaFinalized } from '../backlog/agendaRules.js';
import PublishCard from './PublishCard.jsx';
import SchedulePublishing from './SchedulePublishing.jsx';
import type { ComponentProps } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { Agenda, AgendaCategory, UpdateAgenda } from '../types.js';

interface PacketStageProps extends Omit<ComponentProps<typeof PublishCard>, 'packetUrl'> {
  agenda: Agenda;
  categories: AgendaCategory[];
  me?: UserPayload | null;
  setAgenda: UpdateAgenda;
}

/** Publishing, and the packet as residents will get it. */
export default function PacketStage({ agenda, categories, me = null, setAgenda, ...publish }: PacketStageProps) {
  const packet = `/api/agendas/${agenda.id}/packet.pdf`;
  const final = isAgendaFinalized(agenda, categories);
  return (
    <>
      {final ? (
        <div className="card gap-below">
          <h2 id="agenda-published" className="flush-top gap-below-sm">Published</h2>
          <p className="flush-top">Residents can read this agenda on the city&rsquo;s website.</p>
          <a className="btn" href={packet} target="_blank" rel="noreferrer">Full Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      ) : <PublishCard {...publish} packetUrl={packet} />}
      <MoreDetails label="Other versions and checks" className="card gap-below">
        <div className="actions gap-above-sm">
          <a className="btn sm" href={`${packet}?summary=1`} target="_blank" rel="noreferrer">Summary PDF<span className="sr-only"> (opens in new tab)</span></a>
          <a className="btn sm" href={`/api/agendas/${agenda.id}/packet-print.pdf`} target="_blank" rel="noreferrer">Print Full Packet PDF<span className="sr-only"> (opens in new tab)</span></a>
          <a className="btn sm" href={`${packet}?download=1`} target="_blank" rel="noreferrer">Download Packet<span className="sr-only"> (opens in new tab)</span></a>
          <PdfComplianceButton me={me} url={`${packet}/compliance`} title="Packet PDF" label="Check Accessibility" className="btn sm" />
        </div>
      </MoreDetails>
      {!final && (
        <MoreDetails label="Publish later" className="gap-below" open={Boolean(agenda.scheduled_publish_at)}>
          <SchedulePublishing agenda={agenda} setAgenda={setAgenda} />
        </MoreDetails>
      )}
      <AgendaContentsTab agenda={agenda} />
    </>
  );
}
