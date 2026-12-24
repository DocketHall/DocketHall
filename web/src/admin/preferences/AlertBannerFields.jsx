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

export default function AlertBannerFields({ form, setField }) {
  return (
    <>
      <h2 className="u-m-1p25rem-0-p4rem u-fs-110">Urgent Public Alert Banner</h2>
      <p className="muted u-m-0-0-p75rem u-fs-90">
        Display an urgent notice across the top of the Public Portal (e.g. snow emergency, water shutoff, or City Hall closure).
      </p>
      <label className="u-display-flex u-items-center u-gap-50 u-mb-75 u-cursor-pointer">
        <input
          type="checkbox"
          className="u-w-auto"
          checked={form.alert_enabled}
          onChange={(e) => setField('alert_enabled', e.target.checked)}
        />
        <span>Show urgent alert banner on Public Portal</span>
      </label>
      <div className="row u-mb-75">
        <div className="field u-minw-160px">
          <label htmlFor="pref-alert-level">Severity</label>
          <select id="pref-alert-level" value={form.alert_level} onChange={(e) => setField('alert_level', e.target.value)}>
            <option value="danger">Emergency (Red)</option>
            <option value="warning">Advisory / Notice (Amber)</option>
            <option value="info">Information (Blue)</option>
          </select>
        </div>
        <div className="field u-grow u-minw-200px">
          <label htmlFor="pref-alert-title">Short Title (optional)</label>
          <input
            id="pref-alert-title"
            placeholder="e.g. Snow Emergency"
            value={form.alert_title}
            onChange={(e) => setField('alert_title', e.target.value)}
          />
        </div>
      </div>
      <div className="field u-mb-75">
        <label htmlFor="pref-alert-message">Alert Message</label>
        <textarea
          id="pref-alert-message"
          rows={2}
          placeholder="e.g. No street parking until 8:00 AM tomorrow for snow removal."
          value={form.alert_message}
          onChange={(e) => setField('alert_message', e.target.value)}
        />
      </div>
      <div className="row u-mb-110">
        <div className="field u-flex-2 u-minw-220px">
          <label htmlFor="pref-alert-link-url">Alert Link URL (optional)</label>
          <input
            id="pref-alert-link-url"
            type="url"
            placeholder="https://..."
            value={form.alert_link_url}
            onChange={(e) => setField('alert_link_url', e.target.value)}
          />
        </div>
        <div className="field u-grow u-minw-160px">
          <label htmlFor="pref-alert-link-label">Link Label (optional)</label>
          <input
            id="pref-alert-link-label"
            placeholder="More Details"
            value={form.alert_link_label}
            onChange={(e) => setField('alert_link_label', e.target.value)}
          />
        </div>
      </div>
    </>
  );
}
