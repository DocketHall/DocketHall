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

import { useEffect, useState } from 'react';
import { api } from '../../core/api.js';
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { useToast } from '../../core/toast.jsx';
import { AttachmentRetry, EVIDENCE_TYPES, EvidencePrivacy, uploadEvidence } from './EvidenceUpload.jsx';
import { useOrdinancePresets } from './useOrdinancePresets.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';

export default function ComplaintsFilePage({ me, onNavigate }) {
  const showToast = useToast();
  const initialContact = loadKnownContact(me);
  const presets = useOrdinancePresets();

  const [isAnonymous, setIsAnonymous] = useState(false);
  const [isRealProperty, setIsRealProperty] = useState(true);
  const [complainantName, setComplainantName] = useState(initialContact.name);
  const [complainantEmail, setComplainantEmail] = useState(initialContact.email);
  const [complainantPhone, setComplainantPhone] = useState(initialContact.phone);
  const [complainantAddress, setComplainantAddress] = useState(initialContact.address);

  useEffect(() => {
    if (me?.email) {
      setComplainantEmail(prev => prev || me.email.trim());
    }
  }, [me?.email]);

  const [subjectProperty, setSubjectProperty] = useState('');
  const [subjectPerson, setSubjectPerson] = useState('');
  const [ordinance, setOrdinance] = useState('');
  const [dateObserved, setDateObserved] = useState('');
  const [conduct, setConduct] = useState('');
  const [files, setFiles] = useState([]);
  const [filesConfidential, setFilesConfidential] = useState(false);
  const [fileInputKey, setFileInputKey] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [submittedRec, setSubmittedRec] = useState(null);
  // A complaint that is filed but still missing attachments: { complaint, failed, files }
  const [pending, setPending] = useState(null);
  const [error, setError] = useState(null);
  // The retry panel and the "filed" card replace the pressed button.
  const outcomeRef = useViewFocus(pending ? 'retry' : submittedRec ? 'filed' : null);

  function finish(created) {
    setPending(null);
    setSubmittedRec(created);
    showToast(`Complaint ${created.complaint_number} submitted`, 'ok');
    setConduct('');
    setSubjectProperty('');
    setSubjectPerson('');
    setOrdinance('');
    setDateObserved('');
    setFiles([]);
    setFilesConfidential(false);
    setFileInputKey((k) => k + 1);
  }

  async function attachFiles(created, list) {
    const failed = await uploadEvidence(created, list, filesConfidential);
    if (failed.length) setPending({ complaint: created, failed, files: failed.map((x) => x.file) });
    else finish(created);
  }

  async function retryAttachments() {
    setSubmitting(true);
    try {
      await attachFiles(pending.complaint, pending.files);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!conduct.trim()) {
      setError({ message: 'Please describe the conduct being complained about.', detail: [{ loc: ['body', 'conduct_description'], msg: 'Required' }] });
      return;
    }
    if (!isAnonymous) {
      saveKnownContact({
        name: complainantName,
        email: complainantEmail,
        phone: complainantPhone,
        address: complainantAddress,
      });
    }
    setError(null);
    setSubmitting(true);
    try {
      const created = await api('/api/complaints', {
        method: 'POST',
        body: JSON.stringify({
          intake_channel: isAnonymous ? 'anonymous' : 'written',
          is_anonymous: isAnonymous,
          is_real_property_complaint: isRealProperty,
          complainant_name: isAnonymous ? '' : complainantName,
          complainant_email: isAnonymous ? '' : complainantEmail,
          complainant_phone: isAnonymous ? '' : complainantPhone,
          complainant_address: isAnonymous ? '' : complainantAddress,
          subject_property_address: subjectProperty,
          subject_person_name: subjectPerson,
          ordinance_section: ordinance,
          date_observed: dateObserved,
          conduct_description: conduct,
        }),
      });

      await attachFiles(created, files);
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="page-narrow" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div>
        <h1 style={{ margin: 0 }}>File a Code Complaint</h1>
        <p className="muted" style={{ margin: '4px 0 0' }}>
          There is <strong>no cost or fee</strong> to file a complaint. Pursuant to applicable
          public-records law, your name and contact details are kept{' '}
          <strong>confidential</strong> and are never published in the Complaint Log Book.
        </p>
      </div>

      {submittedRec && (
        <div
          className="card"
          style={{ background: 'var(--cd-green-50)', border: '1px solid var(--cd-green-300)', display: 'grid', gap: 8 }}
        >
          <div ref={outcomeRef} tabIndex={-1}>
            <strong>Complaint Filed:</strong> {submittedRec.complaint_number}
          </div>
          <div className="muted" style={{ fontSize: '.875rem' }}>
            Your complaint has been logged for staff review.
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {!submittedRec.is_anonymous && (
              <button
                type="button"
                className="btn sm primary"
                onClick={() => onNavigate('my-complaints')}
              >
                Track in My Reports
              </button>
            )}
            <button
              type="button"
              className="btn sm"
              onClick={() => onNavigate('complaints-log')}
            >
              View Public Complaint Log Book
            </button>
            <button
              type="button"
              className="btn sm"
              onClick={() => setSubmittedRec(null)}
            >
              File Another Complaint
            </button>
          </div>
        </div>
      )}

      {pending ? (
        <AttachmentRetry
          headingRef={outcomeRef}
          complaint={pending.complaint}
          failed={pending.failed}
          busy={submitting}
          onRetry={retryAttachments}
          onReplace={(list) => setPending((p) => ({ ...p, files: list.length ? list : p.failed.map((x) => x.file) }))}
          onFinish={() => finish(pending.complaint)}
        />
      ) : (
      <form className="card" onSubmit={handleSubmit} style={{ display: 'grid', gap: 14 }}>
        <div
          style={{
            background: 'var(--cd-blue-50)',
            border: '1px solid var(--cd-blue-200)',
            borderRadius: 8,
            padding: 12,
            display: 'grid',
            gap: 8,
          }}
        >
          <strong>Complainant Privacy &amp; Contact (Confidential)</strong>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input
              type="checkbox"
              style={{ width: 'auto', flexShrink: 0 }}
              checked={isAnonymous}
              onChange={(e) => setIsAnonymous(e.target.checked)}
            />
            <span>
              File anonymously (accepted at staff discretion; no personal contact stored)
            </span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer' }}>
            <input
              type="checkbox"
              style={{ width: 'auto', flexShrink: 0 }}
              checked={isRealProperty}
              onChange={(e) => setIsRealProperty(e.target.checked)}
            />
            <span>
              Complaint involves the use of real property (confidential complainant protection)
            </span>
          </label>

          {!isAnonymous && (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(min(210px, 100%), 1fr))',
                gap: 10,
                marginTop: 4,
              }}
            >
              <label>
                <div className="muted" style={{ fontSize: '.75rem' }}>Your Name (Private)</div>
                <input
                  className="input"
                  autoComplete="name"
                  data-field="complainant_name"
                    value={complainantName}
                  onChange={(e) => setComplainantName(e.target.value)}
                  placeholder="Full name (kept confidential)"
                />
              </label>
              <label>
                <div className="muted" style={{ fontSize: '.75rem' }}>Email (Private)</div>
                <input
                  type="email"
                  autoComplete="email"
                  className="input"
                  data-field="complainant_email"
                    value={complainantEmail}
                  onChange={(e) => setComplainantEmail(e.target.value)}
                  placeholder="For staff / Council notice"
                />
              </label>
              <label>
                <div className="muted" style={{ fontSize: '.75rem' }}>Phone (Private)</div>
                <input
                  type="tel"
                  autoComplete="tel"
                  className="input"
                  data-field="complainant_phone"
                    value={complainantPhone}
                  onChange={(e) => setComplainantPhone(e.target.value)}
                  placeholder="(555) 555-0100"
                />
              </label>
              <label>
                <div className="muted" style={{ fontSize: '.75rem' }}>Your Address (Private)</div>
                <input
                  className="input"
                  autoComplete="street-address"
                  data-field="complainant_address"
                    value={complainantAddress}
                  onChange={(e) => setComplainantAddress(e.target.value)}
                  placeholder="Street address"
                />
              </label>
            </div>
          )}
        </div>

        <h2 style={{ margin: '4px 0 0' }}>Complaint Details</h2>
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))',
            gap: 12,
          }}
        >
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Property / Location Involved</div>
            <input
              className="input"
              data-field="subject_property_address"
                    value={subjectProperty}
              onChange={(e) => setSubjectProperty(e.target.value)}
              placeholder="e.g. 123 Main St"
            />
          </label>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Person(s) Involved (if known)</div>
            <input
              className="input"
              data-field="subject_person_name"
                    value={subjectPerson}
              onChange={(e) => setSubjectPerson(e.target.value)}
              placeholder="Optional"
            />
          </label>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Ordinance Provision (if known)</div>
            <input
              className="input"
              list="ordinance-presets"
              data-field="ordinance_section"
                    value={ordinance}
              onChange={(e) => setOrdinance(e.target.value)}
              placeholder="Select or enter code section"
            />
            <datalist id="ordinance-presets">
              {presets.map((opt) => (
                <option key={opt} value={opt} />
              ))}
            </datalist>
          </label>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Date Observed</div>
            <input
              type="date"
              className="input"
              data-field="date_observed"
                    value={dateObserved}
              onChange={(e) => setDateObserved(e.target.value)}
            />
          </label>
        </div>

        <label style={{ display: 'block', width: '100%' }}>
          <div className="muted" style={{ fontSize: '.75rem', marginBottom: 4 }}>Specific Conduct Complained About (required)</div>
          <textarea
            className="input"
            rows={8}
            required
            style={{ width: '100%', minHeight: 180, boxSizing: 'border-box', resize: 'vertical' }}
            data-field="conduct_description"
                    value={conduct}
            onChange={(e) => setConduct(e.target.value)}
            placeholder="Describe the conduct, location, and any prior personal contact attempts..."
          />
        </label>

        <label>
          <div className="muted" style={{ fontSize: '.75rem' }}>Supporting Photos or Documents (optional)</div>
          <input
            key={fileInputKey}
            type="file"
            multiple
            accept={EVIDENCE_TYPES}
            aria-describedby="complaint-evidence-notice"
            onChange={(e) => setFiles(Array.from(e.target.files || []))}
          />
          {files.length > 0 && (
            <div className="muted" style={{ fontSize: '.75rem', marginTop: 4 }}>
              {files.length} file(s) selected
            </div>
          )}
        </label>
        <EvidencePrivacy id="complaint-evidence-notice" confidential={filesConfidential} onChange={setFilesConfidential} />

        <FormError error={error} />
        <div style={{ display: 'flex', gap: 8 }}>
          <BusyButton type="submit" className="btn primary" busy={submitting}>
            {submitting ? 'Submitting...' : 'Submit Complaint (No Fee)'}
          </BusyButton>
        </div>
      </form>
      )}
    </div>
  );
}
