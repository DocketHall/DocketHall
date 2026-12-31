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
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { changedFields } from '../../../core/formFields.js';
import { refresh } from '../../../core/loaded.js';
import { useUnsavedChanges } from '../../../core/unsavedChanges.js';
import { useSpokenMessage } from '../../../core/useSpokenMessage.js';
import type { AgendaPreferencesOut } from '../../../core/apiTypes/index.js';
import BodiesEditor from './BodiesEditor.jsx';
import CategoriesEditor from './CategoriesEditor.jsx';
import CoverSheetFields from './CoverSheetFields.jsx';
import SectionsEditor from './SectionsEditor.jsx';
import { NOTHING_TO_ADD, toPayload, toValues } from './prefsFields.js';

const PAGE = '/app/preferences-agenda';

/** The cover sheet and structure tabs share one form, which keeps what was typed while another tab is open. */
export default function PrefsForm({ start, tab }: { start: AgendaPreferencesOut; tab: string }) {
  const [saved, setSaved] = useState(start);
  const [msg, setMsg] = useState({ text: '', isError: false });
  useSpokenMessage(msg);
  const say = (text: string) => setMsg({ text, isError: false });
  const [adding, setAdding] = useState(NOTHING_TO_ADD);
  useUnsavedChanges(Boolean(adding.body || adding.section || adding.category), { within: PAGE, discard: () => setAdding(NOTHING_TO_ADD) });
  const form = useAppForm({
    values: toValues(saved),
    within: PAGE,
    send: async (values) => {
      const payload = toPayload(values);
      const before = toPayload(saved);
      const changed = changedFields(payload, before);
      // The server chooses for new bodies when it is not told, so it is told what the page shows.
      if (changed.bodies) changed.proposal_bodies = payload.proposal_bodies;
      if (!Object.keys(changed).length) {
        say('No changes to save.');
        return NOT_SENT;
      }
      say('');
      return api<AgendaPreferencesOut>('/api/agendas/preferences', { method: 'PUT', body: JSON.stringify(changed), opened: before });
    },
    done: (answer) => {
      setSaved(answer);
      say('Preferences saved.');
      return refresh('/api/agendas');
    },
  });
  if (tab !== 'cover' && tab !== 'structure') return null;
  const lists = { form, adding, onAdding: (part: Partial<typeof NOTHING_TO_ADD>) => setAdding((now) => ({ ...now, ...part })) };
  return (
    <div className="card">
      <Form of={form}>
        {tab === 'cover' && <CoverSheetFields form={form} storedTime={saved.meeting_time || ''} />}

        {tab === 'structure' && (
        <>
        <BodiesEditor {...lists} />
        <SectionsEditor {...lists} />
        <CategoriesEditor {...lists} />
        </>
        )}

        <BusyButton type="submit" className="btn primary" busy={form.busy}>Save Preferences</BusyButton>
        {msg.text && <div className="ok-msg">{msg.text}</div>}
      </Form>
    </div>
  );
}
