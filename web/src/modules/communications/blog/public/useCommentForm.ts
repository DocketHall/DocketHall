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

import { useEffect, useState, type FormEvent } from 'react';
import type { UserPayload } from '../../../../core/types.js';
import type { PostDetail } from '../types.js';
import { announce } from '../../../../core/announce.js';
import { loadKnownContact, saveKnownContact } from '../../../../core/contactPrefill.js';
import { jsonReq } from './jsonReq.js';

export interface CommentMessage {
  text: string;
  isError: boolean;
  error?: unknown;
}

interface CommentFormOptions {
  me?: UserPayload | null;
  detail: PostDetail | null;
  loadPostDetail: (options?: { quiet?: boolean }) => Promise<void>;
  cMsg: CommentMessage;
  setCMsg: (message: CommentMessage) => void;
}

/** The message is held by the caller, because loading another article clears it. */
export function useCommentForm({ me, detail, loadPostDetail, cMsg, setCMsg }: CommentFormOptions) {
  const initialContact = loadKnownContact(me);
  const [cName, setCName] = useState(initialContact.name);
  const [cEmail, setCEmail] = useState(initialContact.email);
  // The account loads after the page.
  useEffect(() => {
    const known = loadKnownContact(me);
    setCName((typed) => typed || known.name);
    setCEmail((typed) => typed || known.email);
  }, [me]);
  const [cBody, setCBody] = useState('');
  const [cWebsite, setCWebsite] = useState('');
  const [cBusy, setCBusy] = useState(false);

  const handleCommentSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!detail?.post?.id || cBusy) return;
    setCBusy(true);
    setCMsg({ text: '', isError: false });
    try {
      const res = await jsonReq(`/api/blog/public/posts/${detail.post.id}/comments`, {
        method: 'POST',
        body: JSON.stringify({
          author_name: cName.trim(),
          author_email: cEmail.trim(),
          body: cBody.trim(),
          website: cWebsite,
        }),
      });
      saveKnownContact({ name: cName, email: cEmail });
      setCBody('');
      setCWebsite('');
      setCMsg({ text: res.message || 'Comment submitted.', isError: false });
      announce(res.message || 'Comment submitted.');
      await loadPostDetail({ quiet: true });
    } catch (err) {
      setCMsg({ text: (err as Error /* jsonReq throws nothing else */).message, isError: true, error: err });
    } finally {
      setCBusy(false);
    }
  };

  return {
    handleCommentSubmit, cName, setCName, cEmail, setCEmail, cBody, setCBody, cWebsite, setCWebsite, cBusy, cMsg,
  };
}
