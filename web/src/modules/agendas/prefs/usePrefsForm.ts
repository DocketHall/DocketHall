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
import { api, toTimeInputValue } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import type { FormEvent } from 'react';
import type { AgendaCategory, AgendaPreferences, FormMessage } from '../types.js';
import type { AgendaPreferencesOut } from '../../../core/apiTypes/index.js';

/** Preferences as the server sends them, or as typed: the notice hours are then text. */
type PrefsInput = Partial<Omit<AgendaPreferences, 'posting_notice_hours'>> & { posting_notice_hours?: number | string };

/** Preferences in the form the page edits and sends them. */
function toForm(prefs: PrefsInput) {
  const bodies = Array.isArray(prefs.bodies) ? prefs.bodies : [];
  return {
    include_item_cover_sheets: !!prefs.include_item_cover_sheets,
    include_page_numbers: !!prefs.include_page_numbers,
    city_name: (prefs.city_name || '').trim(),
    meeting_location: (prefs.meeting_location || '').trim(),
    meeting_time: toTimeInputValue(prefs.meeting_time),
    other_notes: (prefs.other_notes || '').trim(),
    footer_disclosures: (prefs.footer_disclosures || '').trim(),
    bodies,
    proposal_bodies: bodies.filter((b) => prefs.proposal_bodies?.includes(b)),
    sections: Array.isArray(prefs.sections) ? prefs.sections : [],
    categories: (prefs.categories || []).map((c) => ({ name: c.name, warn_on_leave: !!c.warn_on_leave })),
    posting_notice_hours: Number(prefs.posting_notice_hours ?? 72),
  };
}

/** The preferences being edited (cover sheet and structure tabs share one Save), and what is typed to add to them. */
export default function usePrefsForm(start: AgendaPreferences) {
  const [saved, setSaved] = useState(() => toForm(start));
  const [coverSheets, setCoverSheets] = useState(saved.include_item_cover_sheets);
  const [pageNumbers, setPageNumbers] = useState(saved.include_page_numbers);
  const [cityName, setCityName] = useState(saved.city_name);
  const [meetingLocation, setMeetingLocation] = useState(saved.meeting_location);
  const [meetingTime, setMeetingTime] = useState(saved.meeting_time);
  const [otherNotes, setOtherNotes] = useState(saved.other_notes);
  const [footerDisclosures, setFooterDisclosures] = useState(saved.footer_disclosures);
  const [bodies, setBodies] = useState(saved.bodies);
  const [proposalBodies, setProposalBodies] = useState(saved.proposal_bodies);
  const [sections, setSections] = useState(saved.sections);
  const [categories, setCategories] = useState<AgendaCategory[]>(saved.categories);
  const [newBody, setNewBody] = useState('');
  const [newSection, setNewSection] = useState('');
  const [newCatName, setNewCatName] = useState('');
  const [newCatWarn, setNewCatWarn] = useState(false);
  const [postingNoticeHours, setPostingNoticeHours] = useState(String(saved.posting_notice_hours));
  const [msg, setMsg] = useState<FormMessage>({ text: '', isError: false });
  const [saving, setSaving] = useState(false);
  const [storedTime, setStoredTime] = useState(start.meeting_time || '');

  const fillForm = (prefs: AgendaPreferences) => {
    const form = toForm(prefs);
    setSaved(form);
    setCoverSheets(form.include_item_cover_sheets);
    setPageNumbers(form.include_page_numbers);
    setCityName(form.city_name);
    setMeetingLocation(form.meeting_location);
    setMeetingTime(form.meeting_time);
    setStoredTime(prefs.meeting_time || '');
    setOtherNotes(form.other_notes);
    setFooterDisclosures(form.footer_disclosures);
    setBodies(form.bodies);
    setProposalBodies(form.proposal_bodies);
    setSections(form.sections);
    setCategories(form.categories);
    setPostingNoticeHours(String(form.posting_notice_hours));
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    const form = toForm({
      include_item_cover_sheets: coverSheets,
      include_page_numbers: pageNumbers,
      city_name: cityName,
      meeting_location: meetingLocation,
      meeting_time: meetingTime,
      other_notes: otherNotes,
      footer_disclosures: footerDisclosures,
      bodies,
      proposal_bodies: proposalBodies,
      sections,
      categories,
      posting_notice_hours: postingNoticeHours,
    });
    const changed = Object.fromEntries(Object.entries(form).filter(
      ([name, value]) => JSON.stringify(value) !== JSON.stringify(saved[name as keyof typeof form]),
    ));
    // The server chooses for new bodies when it is not told, so it is told what the page shows.
    if (changed.bodies) changed.proposal_bodies = form.proposal_bodies;
    if (!Object.keys(changed).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setMsg({ text: '', isError: false });
    setSaving(true);
    try {
      fillForm(await api<AgendaPreferencesOut>('/api/agendas/preferences', { method: 'PUT', body: JSON.stringify(changed), opened: saved }));
      setMsg({ text: 'Preferences saved.', isError: false });
      await refresh('/api/agendas');
    } catch (err) {
      // What a failed request or upload throws is an Error.
      setMsg({ text: (err as Error).message, isError: true, error: err });
    } finally {
      setSaving(false);
    }
  };

  return {
    coverSheets, setCoverSheets, pageNumbers, setPageNumbers, cityName, setCityName,
    meetingLocation, setMeetingLocation, meetingTime, setMeetingTime, otherNotes, setOtherNotes,
    footerDisclosures, setFooterDisclosures, bodies, setBodies, proposalBodies, setProposalBodies, sections, setSections,
    categories, setCategories, newBody, setNewBody, newSection, setNewSection, newCatName, setNewCatName,
    newCatWarn, setNewCatWarn, postingNoticeHours, setPostingNoticeHours,
    msg, saving, storedTime, handleSave,
  };
}
