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
import type { PrefsForm } from './types.js';

export default function AlertBannerFields({ form }: { form: PrefsForm }) {
  return (
    <>
      <h2 className="panel-title divided">Urgent Public Alert Banner</h2>
      <p className="muted gap-below flush-top">
        Display an urgent notice across the top of the Public Portal (e.g. snow emergency, water shutoff, or City Hall closure).
      </p>
      <label className="check-option gap-below">
        <input type="checkbox" {...form.register('alert_enabled')} />
        <span>Show urgent alert banner on Public Portal</span>
      </label>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="pref-alert-level">Severity</label>
          <select id="pref-alert-level" {...form.register('alert_level')}>
            <option value="danger">Emergency (Red)</option>
            <option value="warning">Advisory / Notice (Amber)</option>
            <option value="info">Information (Blue)</option>
          </select>
        </div>
        <div className="field field-md">
          <label htmlFor="pref-alert-title">Short Title (optional)</label>
          <input
            id="pref-alert-title"
            placeholder="e.g. Snow Emergency"
            {...form.register('alert_title')}
          />
        </div>
      </div>
      <div className="field gap-below">
        <label htmlFor="pref-alert-message">Alert Message</label>
        <textarea
          id="pref-alert-message"
          rows={2}
          placeholder="e.g. No street parking until 8:00 AM tomorrow for snow removal."
          {...form.register('alert_message')}
        />
      </div>
      <div className="row gap-below">
        <div className="field field-main">
          <label htmlFor="pref-alert-link-url">Alert Link URL (optional)</label>
          <input
            id="pref-alert-link-url"
            type="url"
            placeholder="https://..."
            {...form.register('alert_link_url')}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="pref-alert-link-label">Link Label (optional)</label>
          <input
            id="pref-alert-link-label"
            placeholder="More Details"
            {...form.register('alert_link_label')}
          />
        </div>
      </div>
    </>
  );
}
