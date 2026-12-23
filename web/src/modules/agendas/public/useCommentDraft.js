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

import { useCallback, useMemo, useState } from 'react';
import { api } from '../../../core/api.js';
import { loadKnownContact } from '../../../core/contactPrefill.js';
import { announce } from '../../../core/announce.js';

/** The public comment being written. Kept by the tab, so the words survive moving between meetings. */
export function useCommentDraft(me) {
  const [commentItemId, setCommentItemId] = useState('');
  const [commentBody, setCommentBody] = useState('');
  const [typedCommentName, setTypedCommentName] = useState(null);
  const [commentSubmitting, setCommentSubmitting] = useState(false);
  const [commentMsg, setCommentMsg] = useState('');
  const [commentErr, setCommentErr] = useState(/** @type {string | Error} */ (''));
  const knownName = useMemo(() => loadKnownContact(me).name, [me]);
  const commentName = typedCommentName ?? (knownName.includes('@') ? '' : knownName);

  /** Drops what belonged to the meeting that was open before. */
  const resetComment = useCallback(() => {
    setCommentItemId('');
    setCommentErr('');
    setCommentMsg('');
  }, []);

  async function submitPublicComment(e, { onRequireAuth, selectedAgendaId, setAgendaDetail }) {
    e.preventDefault();
    if (!me) {
      onRequireAuth?.('/app', false, 'Sign in to submit an online public comment.');
      return;
    }
    const text = commentBody.trim();
    const publicName = commentName.trim();
    if (!text || !publicName || !selectedAgendaId || commentSubmitting) return;
    const agendaId = selectedAgendaId;
    setCommentSubmitting(true);
    setCommentErr('');
    setCommentMsg('');
    try {
      const created = await api(`/api/agendas/public/${agendaId}/comments`, {
        method: 'POST',
        body: JSON.stringify({
          agenda_item_id: commentItemId ? Number(commentItemId) : null,
          author_name: publicName,
          body: text,
        }),
      });
      setCommentBody('');
      setCommentMsg('Your public comment has been submitted.');
      announce('Your public comment has been submitted.');
      setAgendaDetail((prev) => (prev?.id === agendaId ? {
        ...prev,
        public_comments: [created, ...(prev.public_comments || [])],
      } : prev));
    } catch (err) {
      setCommentErr(err.message ? err : 'Failed to submit comment.');
    } finally {
      setCommentSubmitting(false);
    }
  }

  return {
    commentItemId, setCommentItemId, commentBody, setCommentBody, commentName, setTypedCommentName,
    commentSubmitting, commentMsg, commentErr, resetComment, submitPublicComment,
  };
}
