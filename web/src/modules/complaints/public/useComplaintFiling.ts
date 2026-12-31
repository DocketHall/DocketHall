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
import { useAppForm } from '../../../core/form.js';
import type { AppForm } from '../../../core/form.js';
import { publicFetch } from '../../../core/publicFetch.js';
import { todayIso } from '../../../core/api.js';
import { validationError } from '../../../core/http.js';
import { accountContact, useLateContact } from '../../../core/contactPrefill.js';
import { coordinateErrors } from './coordinates.js';
import { positionOf } from './pinLocation.js';
import { uploadEvidence } from '../EvidenceUpload.jsx';
import type { FailedFile } from '../../../core/sendEach.js';
import type { FiledComplaint, Resident } from '../types.js';
import type { FiledComplaintOut } from '../../../core/apiTypes/index.js';

const INCIDENT = {
  conduct_description: '',
  subject_property_address: '',
  subject_person_name: '',
  ordinance_section: '',
  date_observed: '',
  latitude: '',
  longitude: '',
  files: [] as ArrayLike<File>,
  files_confidential: false,
};

/** Who complains. It stays in the form for the next complaint. */
const complainantOf = (me: Resident | null | undefined) => {
  const { name, email, phone, address } = accountContact(me);
  return { complainant_name: name, complainant_email: email, complainant_phone: phone, complainant_address: address };
};

const blankFor = (me: Resident | null | undefined) => (
  { ...INCIDENT, is_anonymous: false, is_real_property_complaint: true, ...complainantOf(me) }
);

export type ComplaintFields = ReturnType<typeof blankFor>;
export type ComplaintAppForm = AppForm<ComplaintFields>;

/** A complaint that is filed. `files` go along on the next try, because `failed` were not accepted. */
interface Attaching {
  complaint: FiledComplaint;
  email: string;
  confidential: boolean;
  failed: FailedFile[];
  files: File[];
}

const sendPublic = (body: object) => publicFetch<FiledComplaintOut>('/api/complaints/public', { fallback: 'Failed to submit complaint', body });

function checkComplaint({ conduct_description, date_observed, latitude, longitude }: ComplaintFields) {
  if (!conduct_description.trim()) {
    throw validationError([{ loc: ['body', 'conduct_description'], msg: 'Please describe the specific conduct complained about.' }]);
  }
  const wrong = coordinateErrors(latitude, longitude);
  if (date_observed && date_observed > todayIso()) {
    wrong.unshift({ loc: ['body', 'date_observed'], msg: 'The date observed cannot be in the future.' });
  }
  if (wrong.length) throw validationError(wrong);
}

function bodyOf({ files: _files, files_confidential: _confidential, latitude, longitude, ...values }: ComplaintFields) {
  const hidden = { complainant_name: '', complainant_email: '', complainant_phone: '', complainant_address: '' };
  return {
    ...values,
    ...(values.is_anonymous && hidden),
    ...positionOf({ latitude, longitude }),
    intake_channel: values.is_anonymous ? 'anonymous' : 'written',
  };
}

/**
 * A code complaint and its attachments. Kept by the tab, so switching views keeps what was typed.
 * `onFiled` is told of the complaint once it and its attachments are in; `send` files it; `within` is the address of the tab.
 */
export function useComplaintFiling(
  me: Resident | null | undefined, onFiled: (created: FiledComplaint) => void,
  { send = sendPublic, within }: { send?: (body: object) => Promise<FiledComplaint>; within?: string } = {},
) {
  const [blank] = useState(() => blankFor(me));
  // A complaint that is filed but still missing attachments.
  const [pending, setPending] = useState<Attaching | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [filed, setFiled] = useState<{ complaint: FiledComplaint; email: string } | null>(null);

  function finish({ complaint, email }: Pick<Attaching, 'complaint' | 'email'>) {
    setPending(null);
    setFiled({ complaint, email });
    onFiled(complaint);
  }

  const settle = (sent: Attaching) => {
    if (sent.failed.length) setPending(sent);
    else finish(sent);
  };

  async function attach({ complaint, email, confidential, files }: Omit<Attaching, 'failed'>): Promise<Attaching> {
    const failed = await uploadEvidence(complaint, files, confidential);
    return { complaint, email, confidential, failed, files: failed.map((x) => x.file) };
  }

  const form = useAppForm({
    values: blank,
    blankAfter: (values) => ({ ...values, ...INCIDENT }),
    within,
    send: async (values) => {
      setFiled(null);
      checkComplaint(values);
      // The box may be emptied or filled again while this is on its way.
      const files = Array.from(values.files);
      const complaint = await send(bodyOf(values));
      return attach({ complaint, email: values.complainant_email, confidential: values.files_confidential, files });
    },
    done: settle,
  });
  useLateContact(me, () => form.prefill(complainantOf(me)), accountContact);

  async function retry() {
    setRetrying(true);
    try {
      settle(await attach(pending!));
    } finally {
      setRetrying(false);
    }
  }

  return {
    form, pending, retrying, retry, filed,
    /** Try these files instead of the ones that failed. */
    replaceFiles: (files: File[]) => setPending((p) => p && { ...p, files: files.length ? files : p.failed.map((x) => x.file) }),
    /** Go on without the files that failed. */
    finish: () => finish(pending!),
    forgetFiled: () => setFiled(null),
  };
}
