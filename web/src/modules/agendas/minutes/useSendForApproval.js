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
import { announce } from '../../../core/announce.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';

/** The "send these minutes to an agenda for approval" dialog: its fields and its two requests. */
export default function useSendForApproval({ agenda, setMsg }) {
  const [sendModalOpen, setSendModalOpen] = useState(false);
  const [targetAgendas, setTargetAgendas] = useState([]);
  const [targetAgendaId, setTargetAgendaId] = useState('');
  const [sendSection, setSendSection] = useState('Consent Agenda');
  const [sendTitle, setSendTitle] = useState('');
  const [sendMotion, setSendMotion] = useState('');
  const [sendSectionsList, setSendSectionsList] = useState([]);
  const [sendingApproval, setSendingApproval] = useState(false);
  const [sentTargetInfo, setSentTargetInfo] = useState(null);
  const [sendErr, setSendErr] = useState(null);

  async function openSendForApprovalModal() {
    setSendModalOpen(true);
    setSendErr(null);
    const datePart = agenda.meeting_date ? ` (${formatDateOnly(agenda.meeting_date)})` : '';
    setSendTitle(`Approve Minutes — ${agenda.title}${datePart}`);
    setSendMotion(`Approve the minutes of ${agenda.title}${datePart} as presented.`);
    setMsg({ text: '', isError: false });
    try {
      const [ags, prefs] = await Promise.all([
        fetchAllPages('/api/agendas', { firstPageBare: true }),
        api('/api/agendas/preferences').catch(() => ({})),
      ]);
      const others = (Array.isArray(ags) ? ags : []).filter((a) => a.id !== agenda.id);
      setTargetAgendas(others);
      if (others.length > 0) {
        const unfinalized = others.find((a) => !a.finalized_at) || others[0];
        setTargetAgendaId(String(unfinalized.id));
      } else {
        setTargetAgendaId('');
      }
      const secs = Array.isArray(prefs?.sections) ? prefs.sections : [];
      setSendSectionsList(secs);
      if (secs.length > 0 && !secs.includes(sendSection)) {
        const consent = secs.find((s) => /consent|minutes/i.test(s));
        setSendSection(consent || secs[0]);
      }
    } catch (err) {
      setSendErr(err.message || 'Could not load target agendas');
    }
  }

  async function handleSendForApproval(e) {
    e.preventDefault();
    if (!targetAgendaId) return;
    setSendingApproval(true);
    setSendErr(null);
    setMsg({ text: '', isError: false });
    try {
      const res = await api(`/api/agendas/${agenda.id}/minutes/send-for-approval`, {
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
      announce(`Added ${res.item_title} to ${res.target_agenda_title}`);
    } catch (err) {
      setSendErr(err.message ? err : 'Failed to send minutes to agenda');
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
