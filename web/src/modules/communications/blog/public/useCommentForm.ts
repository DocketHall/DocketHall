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

import { useState, type FormEvent } from 'react';
import { publicFetch } from '../../../../core/publicFetch.js';
import { refresh } from '../../../../core/loaded.js';
import type { UserPayload } from '../../../../core/types.js';
import type { PostDetail } from '../types.js';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../../../core/contactPrefill.js';
import type { SubmittedBlogCommentOut } from '../../../../core/apiTypes/index.js';

export interface CommentMessage {
  text: string;
  isError: boolean;
  error?: unknown;
}

interface CommentFormOptions {
  me?: UserPayload | null;
  detail: PostDetail | null;
}

const NO_MESSAGE: CommentMessage = { text: '', isError: false };

/** A message is about one article: another one opens without it. */
export function useCommentForm({ me, detail }: CommentFormOptions) {
  const postId = detail?.post?.id;
  const [said, setSaid] = useState<{ about?: number; message: CommentMessage }>({ message: NO_MESSAGE });
  const cMsg = said.about === postId ? said.message : NO_MESSAGE;
  const setCMsg = (message: CommentMessage) => setSaid({ about: postId, message });
  const initialContact = loadKnownContact(me);
  const [cName, setCName] = useState(initialContact.name);
  const [cEmail, setCEmail] = useState(initialContact.email);
  useLateContact(me, (known) => {
    setCName((typed) => typed || known.name);
    setCEmail((typed) => typed || known.email);
  });
  const [cBody, setCBody] = useState('');
  const [cWebsite, setCWebsite] = useState('');
  const [cBusy, setCBusy] = useState(false);

  const handleCommentSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!postId || cBusy) return;
    setCBusy(true);
    setCMsg({ text: '', isError: false });
    try {
      const res = await publicFetch<SubmittedBlogCommentOut>(`/api/blog/public/posts/${postId}/comments`, {
        body: {
          author_name: cName.trim(),
          author_email: cEmail.trim(),
          body: cBody.trim(),
          website: cWebsite,
        },
      });
      saveKnownContact({ name: cName, email: cEmail });
      setCBody('');
      setCWebsite('');
      setCMsg({ text: res.message || 'Comment submitted.', isError: false });
      await refresh('/api/blog/public');
    } catch (err) {
      setCMsg({ text: (err as Error /* publicFetch throws nothing else */).message, isError: true, error: err });
    } finally {
      setCBusy(false);
    }
  };

  return {
    handleCommentSubmit, cName, setCName, cEmail, setCEmail, cBody, setCBody, cWebsite, setCWebsite, cBusy, cMsg,
  };
}
