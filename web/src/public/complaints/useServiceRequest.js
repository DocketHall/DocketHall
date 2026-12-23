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
import { loadKnownContact } from '../../core/contactPrefill.js';
import { postPublic } from '../postPublic.js';
import { publicFetch } from '../../modules/records/shared/publicFetch.js';

/** A 311 service request and the status lookup. Kept by the tab, so switching views keeps what was typed. */
export function useServiceRequest(me) {
  const initialContact = loadKnownContact(me);
  const [woForm, setWoForm] = useState({
    category: 'Pothole / Street',
    location: '',
    description: '',
    reporter_name: initialContact.name,
    reporter_email: initialContact.email,
    latitude: '',
    longitude: '',
  });
  const [woDone, setWoDone] = useState(null);
  const [woLookupNum, setWoLookupNum] = useState('');
  const [woLookupRes, setWoLookupRes] = useState(null);
  const [woSubmitting, setWoSubmitting] = useState(false);
  const [woErr, setWoErr] = useState(null);

  useEffect(() => {
    if (me?.email) {
      const em = me.email.trim();
      setWoForm((f) => (f.reporter_email ? f : { ...f, reporter_email: em }));
    }
  }, [me?.email]);

  async function submitRequest(e) {
    e.preventDefault();
    if (woSubmitting) return;
    setWoErr(null);
    setWoSubmitting(true);
    const payload = {
      ...woForm,
      latitude: woForm.latitude !== '' ? Number(woForm.latitude) : null,
      longitude: woForm.longitude !== '' ? Number(woForm.longitude) : null,
    };
    try {
      setWoDone(await postPublic('/api/complaints/work-orders/public', {
        body: payload,
        fallback: 'Unable to submit 311 service request.',
      }));
      setWoForm({ category: 'Pothole / Street', location: '', description: '', reporter_name: '', reporter_email: '', latitude: '', longitude: '' });
    } catch (err) {
      setWoErr(err);
    } finally {
      setWoSubmitting(false);
    }
  }

  function pinLocation() {
    if (!navigator.geolocation) {
      setWoErr('Geolocation is not supported by your browser.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setWoForm((f) => ({
          ...f,
          latitude: pos.coords.latitude.toFixed(6),
          longitude: pos.coords.longitude.toFixed(6),
        }));
      },
      (err) => {
        setWoErr(err?.message || 'Unable to access your GPS location.');
      },
    );
  }

  async function lookUpRequest() {
    if (!woLookupNum.trim()) return;
    try {
      setWoLookupRes(await publicFetch(
        `/api/complaints/work-orders/public-lookup?work_order_number=${encodeURIComponent(woLookupNum.trim())}`,
        { fallback: 'The status could not be checked. Please try again.' },
      ));
    } catch (err) {
      setWoLookupRes({ error: err.message });
    }
  }

  return {
    woForm, setWoForm, woDone, woErr, woSubmitting, submitRequest, pinLocation,
    woLookupNum, setWoLookupNum, woLookupRes, lookUpRequest,
  };
}
