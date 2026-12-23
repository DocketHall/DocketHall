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

import React from 'react';
import { toTimeInputValue } from '../../../core/api.js';

export default function CoverSheetFields({ prefs }) {
  const {
    coverSheets, setCoverSheets, pageNumbers, setPageNumbers, cityName, setCityName,
    meetingLocation, setMeetingLocation, meetingTime, setMeetingTime, storedTime, otherNotes, setOtherNotes,
    footerDisclosures, setFooterDisclosures, postingNoticeHours, setPostingNoticeHours,
  } = prefs;
  const unreadableTime = Boolean(storedTime && !toTimeInputValue(storedTime));
  return (
    <>
    <p className="muted" style={{ marginTop: 0 }}>
      These settings apply to all agendas when generating a PDF packet.
    </p>
    <label style={{ display: 'flex', alignItems: 'center', gap: '.55rem', marginBottom: '.75rem', cursor: 'pointer' }}>
      <input type="checkbox" style={{ width: 'auto' }} checked={coverSheets} onChange={(e) => setCoverSheets(e.target.checked)} />
      <span>Include a cover sheet before each agenda item (with the item title and TOC page number pointing to the cover sheet)</span>
    </label>
    <label style={{ display: 'flex', alignItems: 'center', gap: '.55rem', marginBottom: '1.25rem', cursor: 'pointer' }}>
      <input type="checkbox" style={{ width: 'auto' }} checked={pageNumbers} onChange={(e) => setPageNumbers(e.target.checked)} />
      <span>Add agenda page numbers to each page (e.g. Page 1 of 18)</span>
    </label>

    <h2 style={{ margin: '1rem 0 .75rem', fontSize: '1rem' }}>Cover Sheet Details</h2>
    <div className="row" style={{ marginBottom: '.75rem' }}>
      <div className="field" style={{ flex: 1, minWidth: '200px' }}>
        <label htmlFor="pref-city-name">City Name</label>
        <input id="pref-city-name" placeholder="e.g. City of Northfield" value={cityName} onChange={(e) => setCityName(e.target.value)} />
      </div>
      <div className="field" style={{ flex: 1, minWidth: '220px' }}>
        <label htmlFor="pref-meeting-location">Meeting Location</label>
        <input id="pref-meeting-location" placeholder="e.g. City Hall Council Chambers" value={meetingLocation} onChange={(e) => setMeetingLocation(e.target.value)} />
      </div>
      <div className="field" style={{ minWidth: '150px' }}>
        <label htmlFor="pref-meeting-time">Meeting Time</label>
        <input id="pref-meeting-time" type="time" aria-describedby={unreadableTime ? 'pref-meeting-time-hint' : undefined} value={meetingTime} onChange={(e) => setMeetingTime(e.target.value)} />
        {unreadableTime && <span id="pref-meeting-time-hint" className="muted" style={{ fontSize: '.8rem' }}>Currently &ldquo;{storedTime}&rdquo;; kept unless you pick a time.</span>}
      </div>
    </div>
    <div className="field" style={{ marginBottom: '.75rem' }}>
      <label htmlFor="pref-other-notes">Other Notes / Standing Information</label>
      <textarea id="pref-other-notes" rows={2} placeholder="e.g. Televised live on Channel 12; public comment limited to 3 minutes" value={otherNotes} onChange={(e) => setOtherNotes(e.target.value)} />
    </div>
    <div className="field" style={{ marginBottom: '1.1rem' }}>
      <label htmlFor="pref-footer-disclosures">Page Footer / Accessibility &amp; Legal Disclosures</label>
      <textarea id="pref-footer-disclosures" rows={3} placeholder="e.g. Auxiliary aids and services are available upon request 48 hours prior to the meeting." value={footerDisclosures} onChange={(e) => setFooterDisclosures(e.target.value)} />
    </div>

    <div className="field" style={{ maxWidth: 320, marginBottom: '1rem' }}>
      <label htmlFor="pref-notice-hours">Open-Meeting Posting Notice Window (hours, 0 disables)</label>
      <input
        id="pref-notice-hours"
        type="number"
        min={0}
        max={720}
        value={postingNoticeHours}
        onChange={(e) => setPostingNoticeHours(e.target.value)}
      />
    </div>
    </>
  );
}
