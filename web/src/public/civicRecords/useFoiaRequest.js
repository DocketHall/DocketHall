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
import { loadKnownContact, saveKnownContact } from '../../core/contactPrefill.js';
import { postPublic } from '../postPublic.js';
import { publicFetch } from '../../modules/records/shared/publicFetch.js';

/** A public records request: the form, what came back, and the status lookup. Kept while the panel is closed. */
export function useFoiaRequest(me) {
  const initialContact = loadKnownContact(me);
  const [foiaForm, setFoiaForm] = useState({
    requester_name: initialContact.name,
    requester_email: initialContact.email,
    requester_phone: initialContact.phone,
    subject: '',
    description: '',
  });
  useEffect(() => {
    if (me?.email) {
      setFoiaForm((f) => (f.requester_email ? f : { ...f, requester_email: me.email.trim() }));
    }
  }, [me?.email]);
  const [foiaResult, setFoiaResult] = useState(null);
  const [foiaErr, setFoiaErr] = useState(null);
  const [foiaSubmitting, setFoiaSubmitting] = useState(false);
  const [foiaLookupNum, setFoiaLookupNum] = useState('');
  const [foiaLookupRes, setFoiaLookupRes] = useState(null);

  async function submitFoia(e) {
    e.preventDefault();
    if (foiaSubmitting) return;
    setFoiaErr(null);
    setFoiaSubmitting(true);
    try {
      setFoiaResult(await postPublic('/api/records/requests/public', {
        body: foiaForm,
        fallback: 'Unable to submit public records request.',
      }));
      saveKnownContact({
        name: foiaForm.requester_name,
        email: foiaForm.requester_email,
        phone: foiaForm.requester_phone,
      });
      setFoiaForm((f) => ({ ...f, subject: '', description: '' }));
    } catch (err) {
      setFoiaErr(err);
    } finally {
      setFoiaSubmitting(false);
    }
  }

  async function lookUpFoia() {
    if (!foiaLookupNum.trim()) return;
    try {
      setFoiaLookupRes(await publicFetch(
        `/api/records/requests/public-lookup?request_number=${encodeURIComponent(foiaLookupNum.trim())}`,
        { fallback: 'The status could not be checked. Please try again.' },
      ));
    } catch (err) {
      setFoiaLookupRes({ error: err.message });
    }
  }

  return {
    foiaForm, setFoiaForm, foiaResult, foiaErr, foiaSubmitting, submitFoia,
    foiaLookupNum, setFoiaLookupNum, foiaLookupRes, lookUpFoia,
  };
}
