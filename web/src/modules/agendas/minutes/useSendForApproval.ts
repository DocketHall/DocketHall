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

import { useState } from 'react';
import { api, formatDateOnly } from '../../../core/api.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import type { FormEvent } from 'react';
import type { Agenda, AgendaSummary, FormMessage } from '../types.js';
import type { AgendaOut, AgendaPreferencesOut, MinutesForApprovalOut } from '../../../core/apiTypes/index.js';

interface SendSource {
  agenda: Agenda;
  setMsg: (msg: FormMessage) => void;
}

/** The "send these minutes to an agenda for approval" dialog: its fields and its two requests. */
export default function useSendForApproval({ agenda, setMsg }: SendSource) {
  const [sendModalOpen, setSendModalOpen] = useState(false);
  const [targetAgendas, setTargetAgendas] = useState<AgendaSummary[]>([]);
  const [targetAgendaId, setTargetAgendaId] = useState('');
  const [sendSection, setSendSection] = useState('Consent Agenda');
  const [sendTitle, setSendTitle] = useState('');
  const [sendMotion, setSendMotion] = useState('');
  const [sendSectionsList, setSendSectionsList] = useState<string[]>([]);
  const [sendingApproval, setSendingApproval] = useState(false);
  const [sentTargetInfo, setSentTargetInfo] = useState<{ item_title: string; target_agenda_id: number; target_agenda_title: string } | null>(null);
  const [sendErr, setSendErr] = useState<Error | string | null>(null);

  async function openSendForApprovalModal() {
    setSendModalOpen(true);
    setSendErr(null);
    const datePart = agenda.meeting_date ? ` (${formatDateOnly(agenda.meeting_date)})` : '';
    setSendTitle(`Approve Minutes — ${agenda.title}${datePart}`);
    setSendMotion(`Approve the minutes of ${agenda.title}${datePart} as presented.`);
    setMsg({ text: '', isError: false });
    try {
      const [ags, prefs] = await Promise.all([
        fetchAllPages<AgendaOut>('/api/agendas', { firstPageBare: true }),
        api<AgendaPreferencesOut>('/api/agendas/preferences').catch(() => null),
      ]);
      // Nothing can be added to a finalized agenda.
      const others = (Array.isArray(ags) ? ags : []).filter((a: AgendaSummary) => a.id !== agenda.id && !a.finalized_at);
      setTargetAgendas(others);
      setTargetAgendaId(String(others[0]?.id ?? ''));
      const secs = Array.isArray(prefs?.sections) ? prefs.sections : [];
      setSendSectionsList(secs);
      if (secs.length > 0 && !secs.includes(sendSection)) {
        const consent = secs.find((s: string) => /consent|minutes/i.test(s));
        setSendSection(consent || secs[0]);
      }
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setSendErr((err as Error).message || 'Could not load target agendas');
    }
  }

  async function handleSendForApproval(e: FormEvent) {
    e.preventDefault();
    if (!targetAgendaId) return;
    setSendingApproval(true);
    setSendErr(null);
    setMsg({ text: '', isError: false });
    try {
      const res = await api<MinutesForApprovalOut>(`/api/agendas/${agenda.id}/minutes/send-for-approval`, {
        method: 'POST',
        body: JSON.stringify({
          target_agenda_id: Number(targetAgendaId),
          section: sendSection.trim() || 'Consent Agenda',
          title: sendTitle.trim(),
          recommended_motion: sendMotion.trim(),
        }),
      });
      setSendModalOpen(false);
      setSentTargetInfo(res);
      setMsg({ text: `Added "${res.item_title}" to "${res.target_agenda_title}".`, isError: false });
    } catch (err) {
      setSendErr((err as Error).message ? err as Error : 'Failed to send minutes to agenda');
    } finally {
      setSendingApproval(false);
    }
  }

  return {
    sendModalOpen, setSendModalOpen, targetAgendas, targetAgendaId, setTargetAgendaId,
    sendSection, setSendSection, sendTitle, setSendTitle, sendMotion, setSendMotion,
    sendSectionsList, sendingApproval, sentTargetInfo, sendErr,
    openSendForApprovalModal, handleSendForApproval,
  };
}
