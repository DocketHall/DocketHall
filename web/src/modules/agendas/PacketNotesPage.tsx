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

import { api, formatDateOnly } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import PageHeader from '../../core/PageHeader.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import type { ApiError } from '../../core/http.js';
import type { NoteSavedOut, PacketNotesOut } from '../../core/apiTypes/index.js';

/** One note with its own button. `about` tells the boxes and buttons of the page apart. */
function NoteForm({ address, note, about }: { address: string; note: string; about: string }) {
  const showToast = useToast();
  const form = useAppForm({
    values: { note },
    record: address,
    send: (values, { opened }) => api<NoteSavedOut>(address, { method: 'PUT', body: JSON.stringify(values), opened }),
    done: async () => {
      showToast('Note saved', 'ok');
      await refresh('/api/agendas');
    },
  });
  return (
    <Form of={form} className="stack">
      <Field label={<>My Note<span className="sr-only"> on {about}</span></>}>
        <textarea rows={3} maxLength={20000} {...form.register('note')} />
      </Field>
      <div className="actions">
        <BusyButton type="submit" className="btn sm" busy={form.busy}>Save Note<span className="sr-only"> on {about}</span></BusyButton>
      </div>
    </Form>
  );
}

/** A published meeting with what this person wrote about it for themselves. */
export default function PacketNotesPage({ agendaId }: { agendaId: number }) {
  const address = `/api/agendas/${agendaId}`;
  const { data: meeting, error, failure, reload } = useApi<PacketNotesOut>(`${address}/my-notes`);
  usePageTitle(meeting ? `My Notes: ${meeting.title}` : 'My Notes');
  return (
    <section id="section-packet-notes" className="stack-lg">
      <div><a className="btn" href="/app/finalized-agendas">&larr; Back to Published Agendas</a></div>
      {(failure as ApiError | null)?.status === 404 ? <NotFoundNote what="agenda" /> : error && <LoadError message={error} onRetry={reload} />}
      {!meeting ? !error && <LoadingSkeleton label="Loading your notes…" /> : (
        <>
          <PageHeader
            title={`My Notes: ${meeting.title}`}
            subtitle={[meeting.body, formatDateOnly(meeting.meeting_date, '')].filter(Boolean).join(', ')}
            actions={<a className="btn primary" href={`${address}/packet.pdf`} target="_blank" rel="noreferrer">Full Packet<span className="sr-only"> (opens in new tab)</span></a>}
          />
          <p className="muted flush">
            Only you see these notes in DocketHall. They are in the city&apos;s backups, and a request for public records may reach them.
          </p>
          <div className="card stack">
            <h2 className="flush">The Whole Meeting</h2>
            <NoteForm address={`${address}/my-note`} note={meeting.note} about="the whole meeting" />
          </div>
          {meeting.items.map((item) => (
            <div key={item.agenda_item_id} className="card stack">
              <div>
                {item.section && <div className="muted small-text">{item.section}</div>}
                <h2 className="flush">{item.title}</h2>
                {item.recommended_motion && <p className="flush">{item.recommended_motion}</p>}
              </div>
              <NoteForm address={`${address}/items/${item.agenda_item_id}/my-note`} note={item.note} about={item.title} />
            </div>
          ))}
        </>
      )}
    </section>
  );
}
