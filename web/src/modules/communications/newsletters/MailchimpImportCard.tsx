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

import React, { useRef, useState } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';
import FileInput from '../../../core/FileInput.jsx';
import FormError from '../../../core/FormError.jsx';
import LiveStatus from '../../../core/LiveStatus.jsx';
import { api } from '../../../core/api.js';
import { useWatch } from 'react-hook-form';
import { useAppForm } from '../../../core/form.js';
import { refresh } from '../../../core/loaded.js';
import type { ShowToast } from '../../../core/toast.jsx';
import { counted } from '../../../core/words.js';
import type { AudienceOption, MailchimpImportResult } from './types.js';
import type { MailchimpImportResultOut } from '../../../core/apiTypes/index.js';

interface MailchimpImportCardProps {
  topics: AudienceOption[];
  showToast: ShowToast;
}

export function MailchimpImportCard({ topics, showToast }: MailchimpImportCardProps) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<MailchimpImportResult | null>(null);
  const [msg, setMsg] = useState('');
  const form = useAppForm({
    values: { file: null as File | null, topic: '', dry_run: true, consent_confirmed: false },
    guarded: false,
    send: (values) => {
      setMsg('');
      const body = new FormData();
      body.append('file', values.file!); // the buttons wait for one
      body.append('topic', selectedTopic);
      body.append('dry_run', String(values.dry_run));
      body.append('consent_confirmed', String(values.consent_confirmed));
      return api<MailchimpImportResultOut>('/api/communications/newsletters/import-csv', { method: 'POST', body });
    },
    done: async (res, { dry_run: dryRun }) => {
      setPreview(res);
      if (dryRun) {
        setMsg(`Preview ready: ${counted(res.new, 'new subscriber')} would be added.`);
        return;
      }
      const ok = `Imported ${counted(res.new, 'new subscriber')} (${res.already_subscribed} already subscribed).`;
      setMsg(ok);
      showToast(ok, 'ok');
      if (fileRef.current) fileRef.current.value = '';
      form.set('file', null);
      form.set('consent_confirmed', false);
      await refresh('/api/communications/newsletters');
    },
  });
  const [file, topic, dryRun, consent] = useWatch({ control: form.control, name: ['file', 'topic', 'dry_run', 'consent_confirmed'] });
  const selectedTopic = topics.some((t) => t.id === topic) ? topic : (topics[0]?.id || 'announcements');
  const busyMode = form.busy ? (dryRun ? 'preview' : 'import') : null;

  function submitCsv(asPreview: boolean) {
    form.set('dry_run', asPreview);
    void form.submit();
  }

  return (
    <details className="surface box-pad gap-below">
      <summary className="disclosure">
        Import Subscribers from Mailchimp CSV
      </summary>
      <div className="list-grid gap-above">
        <p className="muted subtitle flush">
          Upload a Mailchimp audience export CSV (with an <code>Email Address</code> or <code>Email</code> column).
          Only valid, deduplicated <code>subscribed</code> addresses are imported; unsubscribed and cleaned contacts are skipped.
          Imported addresses are added as active subscribers right away. They are not sent the confirmation email that people who
          sign up on the website must answer, and someone who unsubscribed from this topic here is not added back.
        </p>
        <FormError error={form.error} />
        <div className="row">
          <div className="field field-md">
            <label htmlFor="mc-topic">Import into Topic</label>
            <select id="mc-topic" value={selectedTopic} onChange={(e) => { form.set('topic', e.target.value); setPreview(null); }}>
              {topics.length > 0 ? (
                topics.map((t) => (
                  <option key={t.id} value={t.id}>{t.label}</option>
                ))
              ) : (
                <option value="announcements">Announcements</option>
              )}
            </select>
          </div>
          <div className="field field-main">
            <label htmlFor="mc-file">Mailchimp Export CSV</label>
            <FileInput
              ref={fileRef}
              id="mc-file"
              kind="spreadsheet"
              onChange={(e) => {
                form.set('file', e.target.files?.[0] ?? null);
                setPreview(null);
                setMsg('');
                form.setError(null);
              }}
            />
          </div>
        </div>
        <label className="check-row">
          <input type="checkbox" {...form.register('consent_confirmed')} />
          <span>Everyone in this file agreed to get these emails, and I understand they will not be sent a confirmation email.</span>
        </label>
        <div className="cluster">
          <BusyButton
            type="button"
            className="btn sm"
            busy={busyMode === 'preview'}
            disabled={!file || busyMode !== null}
            onClick={() => submitCsv(true)}
          >
            {busyMode === 'preview' ? 'Checking…' : 'Preview CSV Import'}
          </BusyButton>
          <BusyButton
            type="button"
            className="btn sm primary"
            busy={busyMode === 'import'}
            disabled={!file || !consent || busyMode !== null}
            onClick={() => submitCsv(false)}
          >
            {busyMode === 'import' ? 'Importing…' : 'Import Subscribers'}
          </BusyButton>
        </div>
        {preview && (
          <div className="surface box-pad" aria-live="polite">
            <strong>{preview.dry_run ? 'Import Preview' : 'Import Complete'}</strong>
            <div className="cluster gap-above">
              <span>Valid: <strong>{preview.valid}</strong></span>
              <span>{preview.dry_run ? 'Will add' : 'Added'}: <strong>{preview.new}</strong></span>
              <span>Already subscribed: <strong>{preview.already_subscribed}</strong></span>
              <span>Skipped (not subscribed): <strong>{preview.skipped_status}</strong></span>
              <span>Invalid: <strong>{preview.invalid}</strong></span>
            </div>
          </div>
        )}
        <LiveStatus className="ok-msg">{msg}</LiveStatus>
      </div>
    </details>
  );
}
