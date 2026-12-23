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
import FormError from './FormError.jsx';
import ModalDialog from './ModalDialog.jsx';
import { useToast } from './toast.jsx';
import { publicData } from './publicRequest.js';

/**
 * Lets anyone, signed in or not, ask for an accessible copy of a document.
 * Each button names its document, so a list of them can be told apart.
 */
export default function RequestAccessibleVersionButton({
  documentTitle = 'PDF Document',
  documentUrl = '',
  sourceType = '',
  sourceId = null,
  label = 'Request an accessible version',
  className = 'btn sm',
}) {
  const showToast = useToast();
  const initialContact = loadKnownContact();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState(initialContact.name);
  const [email, setEmail] = useState(initialContact.email);
  const [phone, setPhone] = useState(initialContact.phone);
  const [notes, setNotes] = useState('');
  const [error, setError] = useState(null);
  const [doneMsg, setDoneMsg] = useState('');
  const doneRef = useRef(null);
  const titleId = useId();
  const nameId = useId();
  const emailId = useId();
  const phoneId = useId();
  const notesId = useId();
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
      const known = loadKnownContact();
      if (known.name) setName(prev => prev || known.name);
      if (known.email) setEmail(prev => prev || known.email);
      if (known.phone) setPhone(prev => prev || known.phone);
    }
  }, [open]);

  // The form and its button are gone once the request is sent.
  useEffect(() => {
    if (doneMsg) doneRef.current?.focus();
  }, [doneMsg]);

  async function submit(e) {
    e.preventDefault();
    if (busy) return;
    saveKnownContact({ name, email, phone });
    setBusy(true);
    setError(null);
    try {
      const res = await api('/api/pdf/public/remediation-requests', {
        method: 'POST',
        body: JSON.stringify({
          source_type: sourceType,
          source_id: sourceId,
          document_title: String(documentTitle).slice(0, 240),
          document_url: documentUrl || (typeof window !== 'undefined' ? window.location.pathname : ''),
          requester_name: name.trim(),
          requester_email: email.trim(),
          requester_phone: phone.trim(),
          notes: notes.trim(),
        }),
      });
      const message = res?.message || 'Your accessibility request has been submitted.';
      setDoneMsg(message);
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
  }

  const cityPhone = String(contact?.contact_phone || '').trim();
  const cityEmail = String(contact?.contact_email || '').trim();
  const who = [contact?.contact_name, contact?.contact_title].filter(Boolean).join(', ');
  const askDirectly = (cityPhone || cityEmail) && (
    <p style={{ margin: 0, fontSize: '.9rem' }}>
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
      {open && (
        <ModalDialog className="modal-backdrop" ariaLabelledBy={titleId} onClose={closeModal}>
          <div className="modal-card sm" style={{ maxWidth: 'min(480px, calc(100vw - 1.5rem))' }}>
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
              <form onSubmit={submit} style={{ display: 'grid', gap: '.65rem' }}>
                <div className="muted" style={{ fontSize: '.85rem' }}>
                  Document: <strong>{documentTitle}</strong>
                </div>
                {askDirectly}
                <p className="muted" style={{ margin: 0, fontSize: '.85rem' }}>Give an email address or phone number so that we can reply.</p>
                <FormError
                  error={error}
                  fields={{ requester_name: nameId, requester_email: emailId, requester_phone: phoneId, notes: notesId }}
                />
                <div className="field">
                  <label htmlFor={nameId}>Your name (optional)</label>
                  <input id={nameId} type="text" autoComplete="name" maxLength={160} value={name} onChange={(e) => setName(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor={emailId}>Email for delivery (optional)</label>
                  <input id={emailId} type="email" autoComplete="email" maxLength={240} value={email} onChange={(e) => setEmail(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor={phoneId}>Phone (optional)</label>
                  <input id={phoneId} type="tel" autoComplete="tel" maxLength={40} value={phone} onChange={(e) => setPhone(e.target.value)} />
                </div>
                <div className="field">
                  <label htmlFor={notesId}>Format or accommodation details</label>
                  <textarea id={notesId} rows={3} maxLength={1500} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="e.g., accessible HTML, tagged PDF, large print" />
                </div>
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
