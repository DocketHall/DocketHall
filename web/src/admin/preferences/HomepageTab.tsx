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
import { useWatch } from 'react-hook-form';
import RichTextEditor from '../../core/RichTextEditor.jsx';
import AlertBannerFields from './AlertBannerFields.jsx';
import type { PrefsForm } from './types.js';

export default function HomepageTab({ form }: { form: PrefsForm }) {
  const [cityTitle, intro] = useWatch({ control: form.control, name: ['city_title', 'home_intro_body'] });
  return (
    <>
      <h2 className="panel-title">Public Portal Welcome &amp; Custom Page Text</h2>
      <p className="muted gap-below flush-top">
        Customize the welcome heading and rich intro text displayed on the Public Portal overview page. Manage main-page blog feed display under <strong>Blog &amp; Articles → Settings</strong>.
      </p>
      <div className="field gap-below">
        <label htmlFor="pref-home-heading">Portal Welcome Heading (blank uses default)</label>
        <input
          id="pref-home-heading"
          placeholder={cityTitle.trim() ? `Welcome to ${cityTitle.trim()}` : 'City Services & Community Hub'}
          {...form.register('home_heading')}
        />
      </div>
      <div className="gap-below">
        <RichTextEditor
          id="pref-home-intro"
          label="Custom Portal Page Text (blank uses default intro)"
          rows={6}
          placeholder="Add custom announcements, City Hall welcome notes, hours, or formatted links..."
          value={intro}
          onChange={(v: string) => form.set('home_intro_body', v)}
        />
      </div>

      <AlertBannerFields form={form} />
    </>
  );
}
