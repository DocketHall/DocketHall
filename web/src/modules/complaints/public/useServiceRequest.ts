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

import { useEffect, useEffectEvent, useState } from 'react';
import { announce } from '../../../core/announce.js';
import { validationError } from '../../../core/http.js';
import { loadKnownContact, saveKnownContact } from '../../../core/contactPrefill.js';
import { publicFetch } from '../../../core/publicFetch.js';
import { coordinateErrors } from './coordinates.js';
import type { FormEvent } from 'react';
import type { UserPayload } from '../../../core/types.js';
import type { ServiceRequestStatus, Thrown } from '../types.js';

/**
 * A 311 service request and the status lookup. Kept by the tab, so switching views keeps what was typed.
 * @param linkedNumber The request that an emailed link names, whose status is looked up at once
 */
export function useServiceRequest(me?: UserPayload | null, linkedNumber = '') {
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
  const [woDone, setWoDone] = useState<(ServiceRequestStatus & { photoError?: string }) | null>(null);
  const [photo, setPhoto] = useState<File | null>(null);
  // A new key empties the file box.
  const [photoBox, setPhotoBox] = useState(0);
  const [woLookupNum, setWoLookupNum] = useState('');
  const [woLookupRes, setWoLookupRes] = useState<ServiceRequestStatus | null>(null);
  const [woLookupErr, setWoLookupErr] = useState<unknown>(null);
  const [woLookupBusy, setWoLookupBusy] = useState(false);
  const [woSubmitting, setWoSubmitting] = useState(false);
  const [woErr, setWoErr] = useState<unknown>(null);

  useEffect(() => {
    if (me?.email) {
      const em = me.email.trim();
      setWoForm((f) => (f.reporter_email ? f : { ...f, reporter_email: em }));
    }
  }, [me?.email]);

  async function submitRequest(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (woSubmitting) return;
    setWoErr(null);
    const wrong = coordinateErrors(woForm.latitude, woForm.longitude);
    if (wrong.length) {
      setWoErr(validationError(wrong));
      return;
    }
    setWoSubmitting(true);
    const payload = {
      ...woForm,
      latitude: woForm.latitude.trim() !== '' ? Number(woForm.latitude) : null,
      longitude: woForm.longitude.trim() !== '' ? Number(woForm.longitude) : null,
    };
    try {
      const done = await publicFetch('/api/complaints/work-orders/public', {
        body: payload,
        fallback: 'Unable to submit 311 service request.',
      });
      // The request is in by now, so a photo that is refused must not look as if nothing was sent.
      let photoError = '';
      if (photo) {
        const sent = new FormData();
        sent.append('work_order_number', done.work_order_number);
        sent.append('file', photo);
        try {
          await publicFetch('/api/complaints/work-orders/public/photo', { body: sent, fallback: 'The photo was not accepted.' });
        } catch (err) {
          photoError = (err as Thrown).message;
        }
        setPhoto(null);
        setPhotoBox((n) => n + 1);
      }
      setWoDone({ ...done, photoError });
      // Kept for the next request and the next form, and the number is ready to check.
      saveKnownContact({ name: woForm.reporter_name, email: woForm.reporter_email });
      setWoLookupNum(done.work_order_number || '');
      setWoLookupRes(null);
      setWoForm((f) => ({ ...f, category: 'Pothole / Street', location: '', description: '', latitude: '', longitude: '' }));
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
        announce('Your location was added to the form.');
      },
      (err) => {
        setWoErr(err?.message || 'Unable to access your GPS location.');
      },
    );
  }

  function chooseLocation({ lat, lon }: { lat: number; lon: number }) {
    setWoForm((f) => ({ ...f, latitude: lat.toFixed(6), longitude: lon.toFixed(6) }));
    announce('The map location was added to the form.');
  }

  function lookUpRequest(e?: FormEvent<HTMLFormElement>) {
    e?.preventDefault?.();
    return lookUp(woLookupNum);
  }

  async function lookUp(typed: string) {
    if (woLookupBusy) return;
    setWoLookupErr(null);
    setWoLookupRes(null);
    const number = typed.trim();
    if (!number) {
      const msg = 'Enter the work order number you were given.';
      setWoLookupErr({ message: msg, detail: [{ loc: ['query', 'work_order_number'], msg }] });
      return;
    }
    setWoLookupBusy(true);
    try {
      const found = await publicFetch(
        `/api/complaints/work-orders/public-lookup?work_order_number=${encodeURIComponent(number)}`,
        { fallback: 'The status could not be checked. Please try again.' },
      );
      setWoLookupRes(found);
      announce(`${found.work_order_number}: ${found.status}`);
    } catch (err) {
      const msg = (err as Thrown).message || 'The status could not be checked. Please try again.';
      setWoLookupErr({ message: msg, detail: [{ loc: ['query', 'work_order_number'], msg }] });
    } finally {
      setWoLookupBusy(false);
    }
  }

  const openLinked = useEffectEvent((number: string) => {
    setWoLookupNum(number);
    lookUp(number);
  });
  useEffect(() => { if (linkedNumber) openLinked(linkedNumber); }, [linkedNumber]);

  return {
    woForm, setWoForm, woDone, woErr, woSubmitting, submitRequest, pinLocation, chooseLocation, setPhoto, photoBox,
    woLookupNum, setWoLookupNum, woLookupRes, woLookupErr, woLookupBusy, lookUpRequest, linkedNumber,
  };
}
