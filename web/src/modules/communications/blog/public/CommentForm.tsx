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
import Field from '../../../../core/Field.jsx';
import BusyButton from '../../../../core/BusyButton.jsx';
import Form from '../../../../core/Form.jsx';
import { useAppForm } from '../../../../core/form.js';
import { refresh } from '../../../../core/loaded.js';
import { publicFetch } from '../../../../core/publicFetch.js';
import SentConfirmation from '../../../../core/SentConfirmation.jsx';
import { EMAIL_LENGTH } from '../../../../core/contactLimits.js';
import { loadKnownContact, saveKnownContact, useLateContact } from '../../../../core/contactPrefill.js';
import type { UserPayload } from '../../../../core/types.js';
import type { SubmittedBlogCommentOut } from '../../../../core/apiTypes/index.js';

/** Give it the number of the article as its `key`: what was typed and said is about that one. */
export default function CommentForm({ postId, policy, me }: { postId: number; policy?: string; me?: UserPayload | null }) {
  const [confirmation, setConfirmation] = useState('');
  const [blank, setBlank] = useState(() => {
    const known = loadKnownContact(me);
    return { author_name: known.name, author_email: known.email, body: '', website: '' };
  });
  const form = useAppForm({
    values: blank,
    send: (values) => {
      setConfirmation('');
      return publicFetch<SubmittedBlogCommentOut>(`/api/blog/public/posts/${postId}/comments`, {
        body: { ...values, author_name: values.author_name.trim(), author_email: values.author_email.trim(), body: values.body.trim() },
      });
    },
    done: async (answer, values) => {
      saveKnownContact({ name: values.author_name, email: values.author_email });
      // The next comment is by the same person.
      setBlank({ ...values, body: '', website: '' });
      setConfirmation(answer.message || 'Comment submitted.');
      await refresh('/api/blog/public');
    },
  });
  useLateContact(me, (known) => form.prefill({ author_name: known.name, author_email: known.email }));
  return (
    <Form of={form} className="surface box-pad">
      <h3 className="card-title gap-below-sm">Leave a Comment</h3>
      <div className="row gap-below">
        <Field label="Your Name" className="field-md" required>
          <input
            id="blog-cm-name"
            autoComplete="name" maxLength={80}
            {...form.register('author_name')}
          />
        </Field>
        <div className="field field-md">
          <label htmlFor="blog-cm-email">Email (optional, never shown publicly)</label>
          <input
            id="blog-cm-email"
            type="email"
            autoComplete="email"
            maxLength={EMAIL_LENGTH}
            {...form.register('author_email')}
          />
        </div>
      </div>
      <input
        type="text"
        tabIndex={-1}
        autoComplete="off"
        aria-hidden="true"
        className="sr-only"
        {...form.register('website')}
      />
      <Field label="Comment" className="gap-below" required>
        <textarea
          id="blog-cm-body" rows={3}
          maxLength={4000}
          placeholder={
            policy === 'moderated'
              ? 'Comments are reviewed by staff before appearing publicly...'
              : 'Share your thoughts on this article...'
          }
          {...form.register('body')}
        />
      </Field>
      <BusyButton type="submit" className="btn primary" busy={form.busy}>
        {form.busy ? 'Submitting…' : 'Submit Comment'}
      </BusyButton>
      {confirmation && <SentConfirmation heading={confirmation} />}
    </Form>
  );
}
