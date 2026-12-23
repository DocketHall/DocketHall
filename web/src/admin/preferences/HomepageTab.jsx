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
import RichTextEditor from '../../core/RichTextEditor.jsx';
import AlertBannerFields from './AlertBannerFields.jsx';

export default function HomepageTab({ form, setField }) {
  return (
    <>
      <h2 style={{ margin: '0 0 .4rem', fontSize: '1.05rem' }}>Public Portal Welcome &amp; Custom Page Text</h2>
      <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
        Customize the welcome heading and rich intro text displayed on the Public Portal overview page. Manage main-page blog feed display under <strong>Blog &amp; Articles → Settings</strong>.
      </p>
      <div className="field" style={{ marginBottom: '.75rem' }}>
        <label htmlFor="pref-home-heading">Portal Welcome Heading (blank uses default)</label>
        <input
          id="pref-home-heading"
          placeholder={form.city_title.trim() ? `Welcome to ${form.city_title.trim()}` : 'City Services & Community Hub'}
          value={form.home_heading}
          onChange={(e) => setField('home_heading', e.target.value)}
        />
      </div>
      <div style={{ marginBottom: '1.25rem' }}>
        <RichTextEditor
          id="pref-home-intro"
          label="Custom Portal Page Text (blank uses default intro)"
          rows={6}
          placeholder="Add custom announcements, City Hall welcome notes, hours, or formatted links..."
          value={form.home_intro_body}
          onChange={(v) => setField('home_intro_body', v)}
        />
      </div>

      <AlertBannerFields form={form} setField={setField} />
    </>
  );
}
