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

import { useWatch } from 'react-hook-form';
import { api } from '../../../core/api.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import type { BrandingOut, SavedBrandingOut } from '../../../core/apiTypes/index.js';

type Settings = BrandingOut | SavedBrandingOut;

const formOf = (b: Settings) => ({
  home_blog_enabled: b.home_blog_enabled !== false,
  home_blog_count: String(Number(b.home_blog_count) || 3),
  home_blog_style: b.home_blog_style === 'full' ? 'full' : 'cards',
  home_blog_position: b.home_blog_position === 'above_services' ? 'above_services' : 'below_services',
  home_blog_heading: b.home_blog_heading || '',
});

/** How the latest posts are shown on the city's main page. */
export default function HomeFeedForm({ settings, onSaved }: { settings: Settings; onSaved: (saved: SavedBrandingOut) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: formOf(settings),
    send: (values, { opened }) => api<SavedBrandingOut>('/api/branding/home-text', {
      method: 'PUT',
      body: JSON.stringify({
        ...values,
        home_blog_count: Math.max(1, Math.min(20, Number(values.home_blog_count) || 3)),
        home_blog_heading: values.home_blog_heading.trim(),
      }),
      opened,
    }),
    done: (answer) => {
      onSaved(answer);
      showToast('Main page blog display settings saved', 'ok');
    },
  });
  const enabled = useWatch({ control: form.control, name: 'home_blog_enabled' });
  return (
    <Form of={form}>
      <label className="check-option strong gap-below">
        <input
          type="checkbox"
          className="keep-size"
          {...form.register('home_blog_enabled')}
        />
        <span>Show recent blog entries on the main page</span>
      </label>
      {enabled && (
        <div className="row gap-below">
          <div className="field input-sm">
            <label htmlFor="blog-adm-home-count">Entries to Show (1–20)</label>
            <input
              id="blog-adm-home-count"
              type="number"
              min={1}
              max={20}
              {...form.register('home_blog_count')}
            />
          </div>
          <div className="field field-md">
            <label htmlFor="blog-adm-home-style">Display Style</label>
            <select
              id="blog-adm-home-style"
              {...form.register('home_blog_style')}
            >
              <option value="cards">Summary Cards</option>
              <option value="full">Full Blog Entries</option>
            </select>
          </div>
          <div className="field field-md">
            <label htmlFor="blog-adm-home-pos">Placement</label>
            <select
              id="blog-adm-home-pos"
              {...form.register('home_blog_position')}
            >
              <option value="below_services">Below City Services</option>
              <option value="above_services">Above City Services</option>
            </select>
          </div>
          <div className="field field-md">
            <label htmlFor="blog-adm-home-heading">Section Heading (optional)</label>
            <input
              id="blog-adm-home-heading"
              placeholder="Latest from the Blog"
              {...form.register('home_blog_heading')}
            />
          </div>
        </div>
      )}
      <BusyButton type="submit" className="btn primary" busy={form.busy}>
        {form.busy ? 'Saving…' : 'Save Display Settings'}
      </BusyButton>
    </Form>
  );
}
