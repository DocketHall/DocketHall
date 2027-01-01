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

import React, { useId, useState } from 'react';
import { usePublicApi } from './usePublicApi.js';
import { api } from './api.js';
import BusyButton from './BusyButton.jsx';
import { loadKnownContact, saveKnownContact, useLateContact } from './contactPrefill.js';
import Field from './Field.jsx';
import Form from './Form.jsx';
import { useAppForm } from './form.js';
import type { AppForm } from './form.js';
import ContactHint from './ContactHint.jsx';
import ModalDialog from './ModalDialog.jsx';
import CloseDialogButton from './CloseDialogButton.jsx';
import SentConfirmation from './SentConfirmation.jsx';
import ModalHeader from './ModalHeader.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from './contactLimits.js';
import type { AccessibilityContactOut, RemediationRequestReceiptOut } from './apiTypes/index.js';

type Me = Parameters<typeof loadKnownContact>[0];

interface RequestableDocument {
  label: string;
  title: string;
  url: string;
  sourceType: string;
  sourceId: number | null;
}

/** The city's accessibility contact (api/app/pdf_accessibility/status.py). */
interface AccessibilityContact {
  contact_name: string;
  contact_title: string;
  contact_phone: string;
  contact_email: string;
  response_business_days: number;
}

interface RequestAccessibleVersionButtonProps {
  documentTitle?: string;
  documentUrl?: string;
  sourceType?: string;
  sourceId?: number | null;
  documents?: RequestableDocument[];
  label?: string;
  className?: string;
  me?: Me;
}

/** The city's accessibility contact, so that asking never depends on this form alone. */
function useCityContact() {
  return usePublicApi<AccessibilityContactOut>('/api/pdf/public/accessibility-contact').data ?? null;
}

function AskDirectly({ contact }: { contact: AccessibilityContact | null }) {
  const cityPhone = String(contact?.contact_phone || '').trim();
  const cityEmail = String(contact?.contact_email || '').trim();
  if (!cityPhone && !cityEmail) return null;
  const who = [contact?.contact_name, contact?.contact_title].filter(Boolean).join(', ');
  return (
    <p className="small-text flush-top flush-bottom">
      You can also ask {who || 'City Hall'} directly:{' '}
      {cityPhone && <>phone <a href={`tel:${cityPhone.replace(/[^+\d]/g, '')}`}>{cityPhone}</a></>}
      {cityPhone && cityEmail && ' or '}
      {cityEmail && <>email <a href={`mailto:${cityEmail}`}>{cityEmail}</a></>}
    </p>
  );
}

interface RequestValues {
  document: string;
  requester_name: string;
  requester_email: string;
  requester_phone: string;
  notes: string;
}

function RequestForm({ form, documentTitle, documents, contact }: {
  form: AppForm<RequestValues>;
  documentTitle: string;
  documents: RequestableDocument[];
  contact: AccessibilityContact | null;
}) {
  const replyHintId = useId();
  return (
    <Form of={form} className="form-stack">
      <p className="field-hint">Document: <strong>{documentTitle}</strong></p>
      <AskDirectly contact={contact} />
      {documents.length > 1 && (
        <Field label="Which document?" required>
          <select {...form.register('document')}>
            <option value="">Choose a document</option>
            {documents.map((d, i) => <option key={d.url} value={i}>{d.label}</option>)}
          </select>
        </Field>
      )}
      <Field label="Your name (optional)">
        <input type="text" autoComplete="name" maxLength={160} {...form.register('requester_name')} />
      </Field>
      <ContactHint id={replyHintId} />
      <Field label="Email">
        <input aria-describedby={replyHintId} type="email" autoComplete="email" maxLength={EMAIL_LENGTH} {...form.register('requester_email')} />
      </Field>
      <Field label="Phone">
        <input aria-describedby={replyHintId} type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('requester_phone')} />
      </Field>
      <Field label="Format or accommodation details (optional)" hint="For example: web page, tagged PDF, large print.">
        <textarea rows={3} maxLength={1500} {...form.register('notes')} />
      </Field>
      <div className="modal-footer">
        <CloseDialogButton />
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Sending…' : 'Submit Request'}</BusyButton>
      </div>
    </Form>
  );
}

type RequestDialogProps = Required<Omit<RequestAccessibleVersionButtonProps, 'label' | 'className'>> & {
  onClose: () => void;
  /** Given the server's words about the request, with its number. */
  onSent: (message: string) => void;
};

/** Drawn only while it is open, so that what was typed goes with it. */
function RequestDialog({ documentTitle, documentUrl, sourceType, sourceId, documents, me, onClose, onSent }: RequestDialogProps) {
  const [doneMsg, setDoneMsg] = useState('');
  const titleId = useId();
  const contact = useCityContact();
  const [known] = useState(() => loadKnownContact(me));
  const form = useAppForm({
    values: { document: '', requester_name: known.name, requester_email: known.email, requester_phone: known.phone, notes: '' },
    send: (values) => {
      const asked = documents.length === 1 ? documents[0] : values.document && documents[Number(values.document)];
      const doc = asked || { title: documentTitle, url: documentUrl, sourceType, sourceId };
      saveKnownContact({ name: values.requester_name, email: values.requester_email, phone: values.requester_phone });
      return api<RemediationRequestReceiptOut>('/api/pdf/public/remediation-requests', {
        method: 'POST',
        body: JSON.stringify({
          source_type: doc.sourceType,
          source_id: doc.sourceId,
          document_title: String(doc.title).slice(0, 240),
          document_url: doc.url || (typeof window !== 'undefined' ? window.location.pathname : ''),
          requester_name: values.requester_name.trim(),
          requester_email: values.requester_email.trim(),
          requester_phone: values.requester_phone.trim(),
          notes: values.notes.trim(),
        }),
      });
    },
    done: (res) => {
      const message = res?.message || 'Your accessibility request has been submitted.';
      setDoneMsg(message);
      onSent(message);
    },
  });
  useLateContact(me, ({ name, email, phone }) => form.prefill({ requester_name: name, requester_email: email, requester_phone: phone }));

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy={titleId} onClose={onClose} busy={form.busy}>
      <div className="modal-card sm">
        <ModalHeader id={titleId}>Request an Accessible Version</ModalHeader>
        {doneMsg ? (
          <div>
            <SentConfirmation heading={doneMsg}><AskDirectly contact={contact} /></SentConfirmation>
            <div className="modal-footer">
              <CloseDialogButton className="btn primary">Close</CloseDialogButton>
            </div>
          </div>
        ) : (
          <RequestForm form={form} documentTitle={documentTitle} documents={documents} contact={contact} />
        )}
      </div>
    </ModalDialog>
  );
}

/**
 * Lets anyone, signed in or not, ask for an accessible copy of a document.
 * Each button names its document, so a list of them can be told apart.
 *
 * Where one button serves several documents, `documents` lists them and the form asks which one is meant.
 */
export default function RequestAccessibleVersionButton({
  documentTitle = 'PDF Document',
  documentUrl = '',
  sourceType = '',
  sourceId = null,
  documents = [],
  label = 'Request an accessible version',
  className = 'btn sm',
  me = null,
}: RequestAccessibleVersionButtonProps) {
  const [open, setOpen] = useState(false);
  // Stays beside the button after the dialog closes: the request number is needed to ask about it.
  const [receipt, setReceipt] = useState('');

  return (
    <>
      <button type="button" className={className} onClick={() => setOpen(true)} aria-haspopup="dialog">
        {label}
        {' '}<span className="sr-only">of {documentTitle}</span>
      </button>
      {receipt && !open && <span className="field-hint">{receipt}</span>}
      {open && (
        <RequestDialog
          documentTitle={documentTitle}
          documentUrl={documentUrl}
          sourceType={sourceType}
          sourceId={sourceId}
          documents={documents}
          me={me}
          onClose={() => setOpen(false)}
          onSent={setReceipt}
        />
      )}
    </>
  );
}
