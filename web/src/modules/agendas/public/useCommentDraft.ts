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

import { useEffect, useEffectEvent, useMemo, useState } from 'react';
import { api } from '../../../core/api.js';
import { loadKnownContact } from '../../../core/contactPrefill.js';
import { useAppForm } from '../../../core/form.js';
import { missingError } from '../../../core/http.js';
import type { UserPayload } from '../../../core/types.js';
import type { PublicAgenda } from '../types.js';
import type { SubmittedCommentOut } from '../../../core/apiTypes/index.js';

/** Asks the visitor to sign in. */
export type RequireAuth = (path: string, register: boolean, reason: string) => void;

export type CommentDraft = ReturnType<typeof useCommentDraft>;

interface CommentSource {
  me: UserPayload | null | undefined;
  /** The meeting that is open. */
  agendaId: number | null;
  /** Changes what is shown of that meeting. */
  changeDetail: (next: (now: PublicAgenda) => PublicAgenda) => void;
}

/** The public comment being written. Kept by the tab, so the words survive moving between meetings. */
export function useCommentDraft({ me, agendaId, changeDetail }: CommentSource) {
  const knownName = useMemo(() => loadKnownContact(me).name, [me]);
  // What the last comment was sent with stays for the next one. Without a name: the one that is known.
  const [last, setLast] = useState<{ agenda_item_id: string; author_name: string | null }>({ agenda_item_id: '', author_name: null });
  const [message, setMessage] = useState('');
  const form = useAppForm({
    values: { agenda_item_id: last.agenda_item_id, author_name: last.author_name ?? (knownName.includes('@') ? '' : knownName), body: '' },
    blankAfter: true,
    within: '/agendas',
    send: ({ agenda_item_id, author_name, body }) => {
      setMessage('');
      if (!author_name.trim()) throw missingError('author_name');
      if (!body.trim()) throw missingError('body');
      return api<SubmittedCommentOut>(`/api/agendas/public/${agendaId}/comments`, {
        method: 'POST',
        body: JSON.stringify({ agenda_item_id: agenda_item_id ? Number(agenda_item_id) : null, author_name: author_name.trim(), body: body.trim() }),
      });
    },
    done: (created, { agenda_item_id, author_name }) => {
      setLast({ agenda_item_id, author_name });
      setMessage('Your public comment has been submitted.');
      changeDetail((now) => ({ ...now, public_comments: [created, ...(now.public_comments || [])] }));
    },
  });

  /** Drops what belonged to the meeting that was open before. */
  const openMeeting = useEffectEvent(() => {
    setLast((now) => ({ ...now, agenda_item_id: '' }));
    form.set('agenda_item_id', '');
    form.setError(null);
    setMessage('');
  });
  useEffect(() => { if (agendaId) openMeeting(); }, [agendaId]);

  return { form, message };
}
