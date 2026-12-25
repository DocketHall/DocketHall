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

import React, { useEffect, useId, useRef, useState } from 'react';
import { announce } from './announce.js';
import { api } from './api.js';
import BusyButton from './BusyButton.jsx';
import { loadKnownContact, saveKnownContact } from './contactPrefill.js';
import Field from './Field.jsx';
import FormError from './FormError.jsx';
import { validationError } from './http.js';
import ModalDialog from './ModalDialog.jsx';
import { useToast } from './toast.jsx';
import { publicData } from './publicRequest.js';

const NO_CONTACT = 'Give an email address or a phone number, so that the city can reply.';

/**
 * Lets anyone, signed in or not, ask for an accessible copy of a document.
 * Each button names its document, so a list of them can be told apart.
 *
 * Where one button serves several documents, `documents` lists them and the form asks which one is meant.
 *
 * @param {{
 *   documentTitle?: string, documentUrl?: string, sourceType?: string, sourceId?: number | null,
 *   documents?: { label: string, title: string, url: string, sourceType: string, sourceId: number | null }[],
 *   label?: string, className?: string,
 *   me?: { email?: string, first_name?: string, last_name?: string } | null,
 * }} props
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
}) {
  const showToast = useToast();
  const initialContact = loadKnownContact(me);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState(initialContact.name);
  const [email, setEmail] = useState(initialContact.email);
  const [phone, setPhone] = useState(initialContact.phone);
  const [notes, setNotes] = useState('');
  const [chosen, setChosen] = useState('');
  const [error, setError] = useState(null);
  const [doneMsg, setDoneMsg] = useState('');
  // Stays beside the button after the dialog closes: the request number is needed to ask about it.
  const [receipt, setReceipt] = useState('');
  const doneRef = useRef(null);
  const titleId = useId();
  const replyHintId = useId();
  const [contact, setContact] = useState(null);

  // The city's accessibility contact, so that asking never depends on this form alone.
  useEffect(() => {
    if (!open) return undefined;
    let active = true;
    publicData('/api/pdf/public/accessibility-contact', null)
      .then((d) => { if (active) setContact(d); })
      .catch(() => {});
    return () => { active = false; };
  }, [open]);

  useEffect(() => {
    if (open) {
      const known = loadKnownContact(me);
      if (known.name) setName(prev => prev || known.name);
      if (known.email) setEmail(prev => prev || known.email);
      if (known.phone) setPhone(prev => prev || known.phone);
    }
  }, [open, me]);

  // The form and its button are gone once the request is sent.
  useEffect(() => {
    if (doneMsg) doneRef.current?.focus();
  }, [doneMsg]);

  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    if (!email.trim() && !phone.trim()) {
      setError(validationError([
        { loc: ['body', 'requester_email'], msg: NO_CONTACT },
        { loc: ['body', 'requester_phone'], msg: '' },
      ]));
      return;
    }
    const asked = documents[Number(chosen)] || (documents.length === 1 ? documents[0] : null);
    const doc = asked || { title: documentTitle, url: documentUrl, sourceType, sourceId };
    saveKnownContact({ name, email, phone });
    setBusy(true);
    setError(null);
    try {
      const res = await api('/api/pdf/public/remediation-requests', {
        method: 'POST',
        body: JSON.stringify({
          source_type: doc.sourceType,
          source_id: doc.sourceId,
          document_title: String(doc.title).slice(0, 240),
          document_url: doc.url || (typeof window !== 'undefined' ? window.location.pathname : ''),
          requester_name: name.trim(),
          requester_email: email.trim(),
          requester_phone: phone.trim(),
          notes: notes.trim(),
        }),
      });
      const message = res?.message || 'Your accessibility request has been submitted.';
      setDoneMsg(message);
      setReceipt(message);
      announce(message);
      showToast('Accessibility request submitted', 'ok');
    } catch (err) {
      setError(err?.message ? err : 'Failed to submit accessibility request');
    } finally {
      setBusy(false);
    }
  }

  function closeModal() {
    setOpen(false);
    setDoneMsg('');
    setError(null);
    setNotes('');
    setChosen('');
  }

  const cityPhone = String(contact?.contact_phone || '').trim();
  const cityEmail = String(contact?.contact_email || '').trim();
  const who = [contact?.contact_name, contact?.contact_title].filter(Boolean).join(', ');
  const askDirectly = (cityPhone || cityEmail) && (
    <p className="small-text flush-top flush-bottom">
      You can also ask {who || 'City Hall'} directly:{' '}
      {cityPhone && <>phone <a href={`tel:${cityPhone.replace(/[^+\d]/g, '')}`}>{cityPhone}</a></>}
      {cityPhone && cityEmail && ' or '}
      {cityEmail && <>email <a href={`mailto:${cityEmail}`}>{cityEmail}</a></>}
    </p>
  );

  return (
    <>
      <button type="button" className={className} onClick={() => setOpen(true)} aria-haspopup="dialog">
        {label}
        {' '}<span className="sr-only">of {documentTitle}</span>
      </button>
      {receipt && !open && <span className="field-hint">{receipt}</span>}
      {open && (
        <ModalDialog className="modal-backdrop" ariaLabelledBy={titleId} onClose={closeModal}>
          <div className="modal-card sm">
            <div className="modal-header">
              <h2 id={titleId}>Request an Accessible Version</h2>
              <button type="button" className="btn sm" aria-label="Close dialog" onClick={closeModal}><span aria-hidden="true">✕</span></button>
            </div>
            {doneMsg ? (
              <div>
                <p ref={doneRef} tabIndex={-1}>{doneMsg}</p>
                {askDirectly}
                <div className="modal-footer">
                  <button type="button" className="btn primary" onClick={closeModal}>Close</button>
                </div>
              </div>
            ) : (
              <form className="form-stack" onSubmit={submit}>
                <p className="field-hint">Document: <strong>{documentTitle}</strong></p>
                {askDirectly}
                <FormError error={error} />
                {documents.length > 1 && (
                  <Field label="Which document?" required>
                    <select name="document" value={chosen} onChange={(e) => setChosen(e.target.value)}>
                      <option value="">Choose a document</option>
                      {documents.map((d, i) => <option key={d.url} value={i}>{d.label}</option>)}
                    </select>
                  </Field>
                )}
                <Field label="Your name (optional)">
                  <input name="requester_name" type="text" autoComplete="name" maxLength={160} value={name} onChange={(e) => setName(e.target.value)} />
                </Field>
                <p className="field-hint" id={replyHintId}>Give an email address or a phone number, or both, so that the city can reply.</p>
                <Field label="Email">
                  <input name="requester_email" aria-describedby={replyHintId} type="email" autoComplete="email" maxLength={240} value={email} onChange={(e) => setEmail(e.target.value)} />
                </Field>
                <Field label="Phone">
                  <input name="requester_phone" aria-describedby={replyHintId} type="tel" autoComplete="tel" maxLength={40} value={phone} onChange={(e) => setPhone(e.target.value)} />
                </Field>
                <Field label="Format or accommodation details (optional)" hint="For example: web page, tagged PDF, large print.">
                  <textarea name="notes" rows={3} maxLength={1500} value={notes} onChange={(e) => setNotes(e.target.value)} />
                </Field>
                <div className="modal-footer">
                  <button type="button" className="btn" onClick={closeModal}>Cancel</button>
                  <BusyButton type="submit" className="btn primary" busy={busy}>{busy ? 'Sending…' : 'Submit Request'}</BusyButton>
                </div>
              </form>
            )}
          </div>
        </ModalDialog>
      )}
    </>
  );
}
