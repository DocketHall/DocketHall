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
import Field from '../../../core/Field.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';
import { toTimeInputValue } from '../../../core/api.js';
import type { PrefsAppForm } from './prefsFields.js';

interface CoverSheetFieldsProps {
  form: PrefsAppForm;
  /** The meeting time as it is saved, which may be words. */
  storedTime: string;
}

export default function CoverSheetFields({ form, storedTime }: CoverSheetFieldsProps) {
  const unreadableTime = Boolean(storedTime && !toTimeInputValue(storedTime));
  return (
    <>
    <p className="muted flush-top">
      These settings apply to all agendas when generating a PDF packet.
    </p>
    <label className="icon-row gap-below clickable">
      <input type="checkbox" className="fit-width" {...form.register('include_item_cover_sheets')} />
      <span>Include a cover sheet before each agenda item (with the item title and TOC page number pointing to the cover sheet)</span>
    </label>
    <label className="icon-row gap-below clickable">
      <input type="checkbox" className="fit-width" {...form.register('include_page_numbers')} />
      <span>Add agenda page numbers to each page (e.g. Page 1 of 18)</span>
    </label>

    <h2 className="panel-title">Cover Sheet Details</h2>
    <div className="row gap-below">
      <div className="field field-md">
        <label htmlFor="pref-city-name">City Name</label>
        <input id="pref-city-name" placeholder="e.g. City of Northfield" {...form.register('city_name')} />
      </div>
      <div className="field field-lg">
        <label htmlFor="pref-meeting-location">Meeting Location</label>
        <input id="pref-meeting-location" placeholder="e.g. City Hall Council Chambers" {...form.register('meeting_location')} />
      </div>
      <div className="field field-sm">
        <label htmlFor="pref-meeting-time">Meeting Time</label>
        <input id="pref-meeting-time" type="time" aria-describedby={unreadableTime ? 'pref-meeting-time-hint' : undefined} {...form.register('meeting_time')} />
        {unreadableTime && <span id="pref-meeting-time-hint" className="muted small-text">Currently &ldquo;{storedTime}&rdquo;; kept unless you pick a time.</span>}
      </div>
    </div>
    <div className="field gap-below">
      <label htmlFor="pref-other-notes">Other Notes / Standing Information</label>
      <textarea id="pref-other-notes" rows={2} placeholder="e.g. Televised live on Channel 12; public comment limited to 3 minutes" {...form.register('other_notes')} />
    </div>
    <div className="field gap-below">
      <label htmlFor="pref-footer-disclosures">Page Footer / Accessibility &amp; Legal Disclosures</label>
      <textarea id="pref-footer-disclosures" rows={3} placeholder="e.g. Auxiliary aids and services are available upon request 48 hours prior to the meeting." {...form.register('footer_disclosures')} />
    </div>

    <div className="field excerpt gap-below">
      <label htmlFor="pref-notice-hours">Open-Meeting Posting Notice Window (hours, 0 disables)<RequiredMark /></label>
      <input
        id="pref-notice-hours"
        type="number"
        required
        min={0}
        max={720}
        {...form.register('posting_notice_hours')}
      />
    </div>

    <h2 className="panel-title">Newspaper Notices</h2>
    <Field label="Official Newspaper" className="gap-below">
      <input placeholder="e.g. Springfield Press" {...form.register('official_newspaper')} />
    </Field>
    <Field label="Hearing Notice (days before the hearing, 0 disables)" required className="excerpt gap-below">
      <input type="number" min={0} max={365} {...form.register('hearing_notice_days')} />
    </Field>
    <Field label="Closing Words of Ordinance Notices" className="gap-below" hint="Printed at the end of each notice, such as the law that it follows.">
      <textarea rows={2} {...form.register('ordinance_notice_closing')} />
    </Field>
    <Field label="City Code Updated Within (days after adoption, 0 disables)" required className="excerpt gap-below">
      <input type="number" min={0} max={365} {...form.register('code_update_days')} />
    </Field>
    </>
  );
}
