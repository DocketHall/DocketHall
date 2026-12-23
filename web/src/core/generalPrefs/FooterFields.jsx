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

/** The public portal footer's text and links. */
export default function FooterFields({ form, setField }) {
  return (
    <>
      <h2 style={{ margin: '1.25rem 0 .4rem', fontSize: '1.05rem' }}>Public Portal Footer</h2>
      <p className="muted" style={{ margin: '0 0 .75rem', fontSize: '.88rem' }}>
        Shown at the bottom of the Public Portal, Permits Portal, and City Code pages.
      </p>
      <div className="field" style={{ marginBottom: '.75rem' }}>
        <label htmlFor="pref-footer-text">Footer Contact / Office Hours Text</label>
        <textarea
          id="pref-footer-text"
          rows={2}
          placeholder="e.g. City Hall · 101 Main St · Mon–Fri 8:00 AM–4:30 PM · (555) 123-4567"
          value={form.footer_text}
          onChange={(e) => setField('footer_text', e.target.value)}
        />
      </div>
      <div className="field" style={{ marginBottom: '.75rem' }}>
        <label htmlFor="pref-footer-numbers">Important Numbers (one per line: name | phone number)</label>
        <textarea
          id="pref-footer-numbers"
          rows={4}
          maxLength={2000}
          placeholder={'Water Emergency | 555-123-4567\nSewer Emergency | 555-123-4568'}
          value={form.footer_important_numbers}
          onChange={(e) => setField('footer_important_numbers', e.target.value)}
        />
        <div className="muted" style={{ fontSize: '.78rem', marginTop: '.25rem' }}>911 is always listed first.</div>
      </div>
      <div className="row" style={{ marginBottom: '1.1rem' }}>
        <div className="field" style={{ flex: 2, minWidth: 220 }}>
          <label htmlFor="pref-city-website-url">Main City Website URL (optional)</label>
          <input
            id="pref-city-website-url"
            type="url"
            placeholder="https://www.cityofexample.gov"
            value={form.city_website_url}
            onChange={(e) => setField('city_website_url', e.target.value)}
          />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 160 }}>
          <label htmlFor="pref-city-website-label">Website Link Label (optional)</label>
          <input
            id="pref-city-website-label"
            placeholder="Visit Main City Website"
            value={form.city_website_label}
            onChange={(e) => setField('city_website_label', e.target.value)}
          />
        </div>
      </div>
      <div className="row" style={{ marginBottom: '1.1rem' }}>
        <div className="field" style={{ flex: 2, minWidth: 220 }}>
          <label htmlFor="pref-directory-url">Contact / Directory URL (shown in Public Portal header, optional)</label>
          <input
            id="pref-directory-url"
            type="url"
            placeholder="https://www.cityofexample.gov/staff-directory/"
            value={form.directory_url}
            onChange={(e) => setField('directory_url', e.target.value)}
          />
        </div>
        <div className="field" style={{ flex: 1, minWidth: 160 }}>
          <label htmlFor="pref-directory-label">Contact / Directory Label (optional)</label>
          <input
            id="pref-directory-label"
            placeholder="Contact / Directory"
            value={form.directory_label}
            onChange={(e) => setField('directory_label', e.target.value)}
          />
        </div>
      </div>
    </>
  );
}
