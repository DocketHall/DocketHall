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

import { useState } from 'react';
import { publicFetch } from '../../../core/publicFetch.js';
import { announce } from '../../../core/announce.js';
import { todayIso } from '../../../core/api.js';
import { validationError } from '../../../core/http.js';
import { loadKnownContact, useLateContact, saveKnownContact } from '../../../core/contactPrefill.js';
import { coordinateErrors } from './coordinates.js';
import { uploadEvidence } from '../EvidenceUpload.jsx';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { FailedUpload } from '../EvidenceUpload.jsx';
import type { Complaint, Thrown } from '../types.js';
import { receiptNote } from '../../../core/receiptNote.js';

const sendPublic = (body: object): Promise<Complaint> => publicFetch('/api/complaints/public', { fallback: 'Failed to submit complaint', body });

/**
 * A code complaint and its attachments. Kept by the tab, so switching views keeps what was typed.
 * `onFiled` is told of the complaint once it and its attachments are in; `send` files it.
 */
export function useComplaintFiling(me: UserPayload | null | undefined, onFiled: (created: Complaint) => void, send = sendPublic) {
  const initialContact = loadKnownContact(me);
  const [isAnonymous, setIsAnonymous] = useState(false);
  const [isRealProperty, setIsRealProperty] = useState(true);
  const [complainantName, setComplainantName] = useState(() => initialContact.name);
  const [complainantEmail, setComplainantEmail] = useState(() => initialContact.email);
  const [complainantPhone, setComplainantPhone] = useState(() => initialContact.phone);
  const [complainantAddress, setComplainantAddress] = useState(() => initialContact.address);

  useLateContact(me, (known) => {
    setComplainantName((typed) => typed || known.name);
    setComplainantEmail((typed) => typed || known.email);
    setComplainantPhone((typed) => typed || known.phone);
    setComplainantAddress((typed) => typed || known.address);
  });
  const [subjectProperty, setSubjectProperty] = useState('');
  const [subjectPerson, setSubjectPerson] = useState('');
  const [ordinance, setOrdinance] = useState('');
  const [dateObserved, setDateObserved] = useState('');
  const [conduct, setConduct] = useState('');
  const [compLat, setCompLat] = useState('');
  const [compLng, setCompLng] = useState('');
  const [files, setFiles] = useState<File[]>([]);
  const [filesConfidential, setFilesConfidential] = useState(false);
  const [fileInputKey, setFileInputKey] = useState(0);
  // A complaint that is filed but still missing attachments: { complaint, failed, files }
  const [pending, setPending] = useState<{ complaint: Complaint; failed: FailedUpload[]; files: File[] } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [formMsg, setFormMsg] = useState<{ text: string; isError: boolean; error?: unknown; number?: string }>({ text: '', isError: false });

  const clearFormMsg = () => setFormMsg({ text: '', isError: false });

  function finishFiling(created: Complaint) {
    setPending(null);
    setFormMsg({
      text: `Complaint ${created.complaint_number} filed at no cost. Confidential complainant details are protected under applicable public-records law. ${receiptNote(created.receipt_held_back, complainantEmail)}`.trim(),
      isError: false,
      number: created.complaint_number,
    });
    setConduct('');
    setSubjectProperty('');
    setSubjectPerson('');
    setOrdinance('');
    setDateObserved('');
    setCompLat('');
    setCompLng('');
    setFiles([]);
    setFilesConfidential(false);
    setFileInputKey((k) => k + 1);
    onFiled(created);
  }

  async function attachFiles(created: Complaint, list: File[]) {
    const failed = await uploadEvidence(created, list, filesConfidential);
    if (failed.length) setPending({ complaint: created, failed, files: failed.map((x) => x.file) });
    else finishFiling(created);
  }

  async function retryAttachments() {
    setSubmitting(true);
    try {
      await attachFiles(pending!.complaint, pending!.files);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleFileComplaint(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (submitting) return;
    setFormMsg({ text: '', isError: false });
    if (!conduct.trim()) {
      const text = 'Please describe the specific conduct complained about.';
      setFormMsg({ text, isError: true, error: { message: text, detail: [{ loc: ['body', 'conduct_description'], msg: text }] } });
      return;
    }
    const wrong = coordinateErrors(compLat, compLng);
    if (dateObserved && dateObserved > todayIso()) {
      wrong.unshift({ loc: ['body', 'date_observed'], msg: 'The date observed cannot be in the future.' });
    }
    if (wrong.length) {
      const error = validationError(wrong);
      setFormMsg({ text: error.message, isError: true, error });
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
    setSubmitting(true);
    try {
      const created = await send({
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
        latitude: compLat !== '' ? Number(compLat) : null,
        longitude: compLng !== '' ? Number(compLng) : null,
      });
      await attachFiles(created, files);
    } catch (err) {
      setFormMsg({ text: (err as Thrown).message || 'Failed to submit complaint', isError: true, error: err });
    } finally {
      setSubmitting(false);
    }
  }

  function pinComplaintLocation() {
    if (!navigator.geolocation) {
      setFormMsg({ text: 'Geolocation is not supported by your browser.', isError: true });
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCompLat(pos.coords.latitude.toFixed(6));
        setCompLng(pos.coords.longitude.toFixed(6));
        announce('Your location was added to the form.');
      },
      (err) => {
        setFormMsg({ text: err?.message || 'Unable to access your GPS location.', isError: true });
      },
    );
  }

  return {
    isAnonymous, setIsAnonymous, isRealProperty, setIsRealProperty, complainantName, setComplainantName,
    complainantEmail, setComplainantEmail, complainantPhone, setComplainantPhone, complainantAddress, setComplainantAddress,
    subjectProperty, setSubjectProperty, subjectPerson, setSubjectPerson, ordinance, setOrdinance, dateObserved, setDateObserved,
    conduct, setConduct, compLat, setCompLat, compLng, setCompLng, setFiles, filesConfidential, setFilesConfidential,
    fileInputKey, pending, setPending, submitting, formMsg, clearFormMsg, finishFiling, retryAttachments, handleFileComplaint, pinComplaintLocation,
  };
}
