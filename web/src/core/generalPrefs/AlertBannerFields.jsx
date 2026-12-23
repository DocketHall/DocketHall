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
      <h2 style={{ margin: '1.25rem 0 .4rem', fontSize: '1.05rem' }}>Urgent Public Alert Banner</h2>
      <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
        Display an urgent notice across the top of the Public Portal (e.g. snow emergency, water shutoff, or City Hall closure).
      </p>
      <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: '.75rem', cursor: 'pointer' }}>
        <input
          type="checkbox"
          style={{ width: 'auto' }}
          checked={form.alert_enabled}
          onChange={(e) => setField('alert_enabled', e.target.checked)}
        />
        <span>Show urgent alert banner on Public Portal</span>
      </label>
      <div className="row" style={{ marginBottom: '.75rem' }}>
        <div className="field" style={{ minWidth: 160 }}>
          <label htmlFor="pref-alert-level">Severity</label>
          <select id="pref-alert-level" value={form.alert_level} onChange={(e) => setField('alert_level', e.target.value)}>
            <option value="danger">Emergency (Red)</option>
            <option value="warning">Advisory / Notice (Amber)</option>
            <option value="info">Information (Blue)</option>
          </select>
        </div>
        <div className="field" style={{ flex: 1, minWidth: 200 }}>
          <label htmlFor="pref-alert-title">Short Title (optional)</label>
          <input
            id="pref-alert-title"
            placeholder="e.g. Snow Emergency"
            value={form.alert_title}
            onChange={(e) => setField('alert_title', e.target.value)}
          />
        </div>
      </div>
      <div className="field" style={{ marginBottom: '.75rem' }}>
        <label htmlFor="pref-alert-message">Alert Message</label>
        <textarea
          id="pref-alert-message"
          rows={2}
          placeholder="e.g. No street parking until 8:00 AM tomorrow for snow removal."
          value={form.alert_message}
          onChange={(e) => setField('alert_message', e.target.value)}
        />
      </div>
      <div className="row" style={{ marginBottom: '1.1rem' }}>
        <div className="field" style={{ flex: 2, minWidth: 220 }}>
          <label htmlFor="pref-alert-link-url">Alert Link URL (optional)</label>
          <input
            id="pref-alert-link-url"
            type="url"
            placeholder="https://..."
            value={form.alert_link_url}
            onChange={(e) => setField('alert_link_url', e.target.value)}
          />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 160 }}>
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
