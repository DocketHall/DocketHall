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
import { api } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import type { FormEvent } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';

interface AddBacklogOptions {
  showToast: ShowToast;
  setTab: (tab: string) => void;
  loadAll: () => Promise<void>;
}

/** The Add Todo form's fields, kept while the person looks at the list. */
export default function useAddBacklogItem({ showToast, setTab, loadAll }: AddBacklogOptions) {
  const [title, setTitle] = useState('');
  const [assignedTo, setAssignedTo] = useState('');
  const [targetBody, setTargetBody] = useState('');
  const [targetDate, setTargetDate] = useState('');
  const [recurrence, setRecurrence] = useState('none');
  const [recMonth, setRecMonth] = useState('1');
  const [section, setSection] = useState('');
  const [presenter, setPresenter] = useState('');
  const [motion, setMotion] = useState('');
  const [fiscal, setFiscal] = useState('');
  const [description, setDescription] = useState('');
  const [folder, setFolder] = useState('');
  const [formErr, setFormErr] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setFormErr(null);
    const restore = holdFocus();
    setBusy(true);
    try {
      await api('/api/agendas/backlog', {
        method: 'POST',
        body: JSON.stringify({
          title: title.trim(),
          description: description.trim(),
          section: section.trim(),
          presenter: presenter.trim(),
          recommended_motion: motion.trim(),
          fiscal_impact: fiscal.trim(),
          target_body: targetBody,
          target_date: targetDate || null,
          assigned_to: assignedTo.trim(),
          recurrence,
          recurrence_month: recurrence === 'first_agenda_month' ? Number(recMonth) : null,
          folder: folder.trim(),
        }),
      });
      setTitle(''); setAssignedTo(''); setTargetBody(''); setTargetDate('');
      setRecurrence('none'); setSection(''); setPresenter(''); setMotion(''); setFiscal(''); setDescription(''); setFolder('');
      showToast('Added to Todos & Backlog', 'ok');
      setTab('list');
      await loadAll();
      restore();
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setFormErr(err as Error);
    } finally {
      setBusy(false);
    }
  };

  return {
    title, setTitle, assignedTo, setAssignedTo, targetBody, setTargetBody, targetDate, setTargetDate,
    recurrence, setRecurrence, recMonth, setRecMonth, section, setSection, presenter, setPresenter,
    motion, setMotion, fiscal, setFiscal, description, setDescription, folder, setFolder, formErr, busy, handleCreate,
  };
}
