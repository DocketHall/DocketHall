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

import { useEffect, useState, type FormEvent } from 'react';
import type { BoardSeat, CityLocation, CommunityResource, DirectoryContact, Faq } from '../../types.js';
import type { useDirectoryData } from './useDirectoryData.js';
import { api } from '../../../../core/api.js';
import { changedFields, formPayload } from '../../../../core/formFields.js';
import { useToast } from '../../../../core/toast.jsx';
import { useEditAddress } from '../../../../core/useEditAddress.js';
import { useViewFocus } from '../../../../core/useViewFocus.js';
import { EMPTY_CONTACT, EMPTY_FAQ, EMPTY_RESOURCE, EMPTY_BOARD, EMPTY_LOCATION,
  type BoardDraft, type ContactDraft, type FaqDraft, type LocationDraft, type ResourceDraft } from './constants.js';

/** What the tabs of the Directory screen read: the records, the forms and what can be done with them. */
export type DirectoryVm = ReturnType<typeof useDirectoryData> & ReturnType<typeof useDirectoryEditors> & {
  tab: string;
  setTab: (tab: string) => void;
  tabs: string[];
  resourcesOn: boolean;
};

export function useDirectoryEditors(data: ReturnType<typeof useDirectoryData>) {
  const { openedRef, contacts, resources, boards, faqs, locations, loadAll } = data;
  const [contactForm, setContactForm] = useState<ContactDraft>({ ...EMPTY_CONTACT });
  const [editContactId, setEditContactId] = useState<number | null>(null);
  const contactHeadingRef = useViewFocus(editContactId);
  const [contactError, setContactError] = useState<unknown>(null);
  useEffect(() => { setContactError(null); }, [editContactId]);

  const [faqForm, setFaqForm] = useState<FaqDraft>({ ...EMPTY_FAQ });
  const [editFaqId, setEditFaqId] = useState<number | null>(null);
  const faqHeadingRef = useViewFocus(editFaqId);
  const [faqError, setFaqError] = useState<unknown>(null);
  useEffect(() => { setFaqError(null); }, [editFaqId]);

  const [resourceForm, setResourceForm] = useState<ResourceDraft>({ ...EMPTY_RESOURCE });
  const [editResourceId, setEditResourceId] = useState<number | null>(null);
  const resourceHeadingRef = useViewFocus(editResourceId);
  const [resourceError, setResourceError] = useState<unknown>(null);
  useEffect(() => { setResourceError(null); }, [editResourceId]);

  const [boardForm, setBoardForm] = useState<BoardDraft>({ ...EMPTY_BOARD });
  const [editBoardId, setEditBoardId] = useState<number | null>(null);
  const boardHeadingRef = useViewFocus(editBoardId);
  const [boardError, setBoardError] = useState<unknown>(null);
  useEffect(() => { setBoardError(null); }, [editBoardId]);

  const [locForm, setLocForm] = useState<LocationDraft>({ ...EMPTY_LOCATION });
  const [editLocId, setEditLocId] = useState<number | null>(null);
  const locHeadingRef = useViewFocus(editLocId);
  const [locationError, setLocationError] = useState<unknown>(null);
  useEffect(() => { setLocationError(null); }, [editLocId]);

  const [busy, setBusy] = useState(false);
  const showToast = useToast();
  const openContact = (row: DirectoryContact) => { openedRef.current.contact = row; setEditContactId(row.id); setContactForm({ ...row }); };
  useEditAddress('contact', {
    rows: contacts, editingId: editContactId, open: openContact,
    close: () => { setEditContactId(null); setContactForm({ ...EMPTY_CONTACT }); },
  });
  const openResource = (row: CommunityResource) => { openedRef.current.resource = row; setEditResourceId(row.id); setResourceForm({ ...row }); };
  useEditAddress('resource', {
    rows: resources, editingId: editResourceId, open: openResource,
    close: () => { setEditResourceId(null); setResourceForm({ ...EMPTY_RESOURCE }); },
  });
  const openBoard = (row: BoardSeat) => { openedRef.current.board = row; setEditBoardId(row.id); setBoardForm({ ...row }); };
  useEditAddress('board', {
    rows: boards, editingId: editBoardId, open: openBoard,
    close: () => { setEditBoardId(null); setBoardForm({ ...EMPTY_BOARD }); },
  });
  const openFaq = (row: Faq) => { openedRef.current.faq = row; setEditFaqId(row.id); setFaqForm({ ...row }); };
  useEditAddress('faq', {
    rows: faqs, editingId: editFaqId, open: openFaq,
    close: () => { setEditFaqId(null); setFaqForm({ ...EMPTY_FAQ }); },
  });
  const openLocation = (row: CityLocation) => { openedRef.current.location = row; setEditLocId(row.id); setLocForm({ ...row }); };
  useEditAddress('location', {
    rows: locations, editingId: editLocId, open: openLocation,
    close: () => { setEditLocId(null); setLocForm({ ...EMPTY_LOCATION }); },
  });

  const saveContact = async (e: FormEvent) => {
    e.preventDefault();
    setContactError(null);
    if (!contactForm.name.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_CONTACT, contactForm);
      if (editContactId) {
        const opened = formPayload(EMPTY_CONTACT, openedRef.current.contact! /* kept when it was opened */);
        await api(`/api/directory/contacts/${editContactId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, opened)), opened });
        showToast('Contact updated', 'ok');
      } else {
        await api('/api/directory/contacts', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Contact added', 'ok');
      }
      setContactForm({ ...EMPTY_CONTACT });
      setEditContactId(null);
      await loadAll();
    } catch (err) {
      setContactError(err);
    } finally {
      setBusy(false);
    }
  };

  const saveFaq = async (e: FormEvent) => {
    e.preventDefault();
    setFaqError(null);
    if (!faqForm.question.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_FAQ, faqForm);
      payload.category = payload.category || 'General';
      if (editFaqId) {
        const opened = formPayload(EMPTY_FAQ, openedRef.current.faq! /* kept when it was opened */);
        await api(`/api/directory/faqs/${editFaqId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, opened)), opened });
        showToast('FAQ updated', 'ok');
      } else {
        await api('/api/directory/faqs', { method: 'POST', body: JSON.stringify(payload) });
        showToast('FAQ added', 'ok');
      }
      setFaqForm({ ...EMPTY_FAQ });
      setEditFaqId(null);
      await loadAll();
    } catch (err) {
      setFaqError(err);
    } finally {
      setBusy(false);
    }
  };

  const saveResource = async (e: FormEvent) => {
    e.preventDefault();
    setResourceError(null);
    if (!resourceForm.name.trim()) return;
    setBusy(true);
    try {
      const payload = formPayload(EMPTY_RESOURCE, resourceForm);
      payload.category = payload.category || 'Local Business';
      if (editResourceId) {
        const opened = formPayload(EMPTY_RESOURCE, openedRef.current.resource! /* kept when it was opened */);
        await api(`/api/directory/resources/${editResourceId}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, opened)), opened });
        showToast('Resource updated', 'ok');
      } else {
        await api('/api/directory/resources', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Resource added', 'ok');
      }
      setResourceForm({ ...EMPTY_RESOURCE });
      setEditResourceId(null);
      await loadAll();
    } catch (err) {
      setResourceError(err);
    } finally {
      setBusy(false);
    }
  };

  return { contactHeadingRef, faqHeadingRef, resourceHeadingRef, boardHeadingRef, locHeadingRef, showToast, openContact, openResource, openBoard, openFaq, openLocation, saveContact, saveFaq, saveResource, contactForm, setContactForm, editContactId, setEditContactId, contactError, setContactError, faqForm, setFaqForm, editFaqId, setEditFaqId, faqError, setFaqError, resourceForm, setResourceForm, editResourceId, setEditResourceId, resourceError, setResourceError, boardForm, setBoardForm, editBoardId, setEditBoardId, boardError, setBoardError, locForm, setLocForm, editLocId, setEditLocId, locationError, setLocationError, busy, setBusy };
}
