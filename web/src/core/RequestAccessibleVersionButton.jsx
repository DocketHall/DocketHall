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
import { api } from './api.js';
import { loadKnownContact, saveKnownContact } from './contactPrefill.js';
import { useToast } from './toast.jsx';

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
  const [notes, setNotes] = useState('');
  const [doneMsg, setDoneMsg] = useState('');
  const dlgRef = useRef(null);
  const titleId = useId();
  const nameId = useId();
  const emailId = useId();
  const notesId = useId();

  useEffect(() => {
    const dlg = dlgRef.current;
    if (!dlg) return;
    if (open) {
      const known = loadKnownContact();
      if (known.name) setName(prev => prev || known.name);
      if (known.email) setEmail(prev => prev || known.email);
      if (!dlg.open) dlg.showModal();
    }
    if (!open && dlg.open) dlg.close();
  }, [open]);

  async function submit(e) {
    e.preventDefault();
    saveKnownContact({ name, email });
    setBusy(true);
    try {
      const res = await api('/api/pdf/public/remediation-requests', {
        method: 'POST',
        body: JSON.stringify({
          source_type: sourceType,
          source_id: sourceId,
          document_title: documentTitle,
          document_url: documentUrl || (typeof window !== 'undefined' ? window.location.pathname : ''),
          requester_name: name.trim(),
          requester_email: email.trim(),
          notes: notes.trim(),
        }),
      });
      setDoneMsg(res?.message || 'Your accessibility request has been submitted.');
      showToast('Accessibility request submitted', 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to submit accessibility request', 'error');
    } finally {
      setBusy(false);
    }
  }

  function closeModal() {
    setOpen(false);
    setDoneMsg('');
    setNotes('');
  }

  return (
    <>
      <button type="button" className={className} onClick={() => setOpen(true)}>
        {label}
      </button>
      <dialog
        ref={dlgRef}
        aria-labelledby={titleId}
        onCancel={(e) => { e.preventDefault(); closeModal(); }}
        style={{ maxWidth: 480, width: '92vw' }}
      >
        <h2 id={titleId} style={{ marginTop: 0 }}>Request an Accessible Version</h2>
        {doneMsg ? (
          <div>
            <p>{doneMsg}</p>
            <div className="dialog-actions">
              <button type="button" className="btn primary" onClick={closeModal}>Close</button>
            </div>
          </div>
        ) : (
          <form onSubmit={submit} style={{ display: 'grid', gap: '.65rem' }}>
            <div className="muted" style={{ fontSize: '.85rem' }}>
              Document: <strong>{documentTitle}</strong>
            </div>
            <div>
              <label htmlFor={nameId} className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.2rem' }}>Your name (optional)</label>
              <input id={nameId} type="text" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div>
              <label htmlFor={emailId} className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.2rem' }}>Email for delivery (optional)</label>
              <input id={emailId} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label htmlFor={notesId} className="muted" style={{ fontSize: '.82rem', display: 'block', marginBottom: '.2rem' }}>Format or accommodation details</label>
              <textarea id={notesId} rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="e.g., accessible HTML, tagged PDF, large print" />
            </div>
            <div className="dialog-actions">
              <button type="button" className="btn" onClick={closeModal}>Cancel</button>
              <button type="submit" className="btn primary" disabled={busy}>{busy ? 'Sending…' : 'Submit Request'}</button>
            </div>
          </form>
        )}
      </dialog>
    </>
  );
}
