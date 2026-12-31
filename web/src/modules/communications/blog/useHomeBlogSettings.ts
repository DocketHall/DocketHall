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

import { useState, type FormEvent } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import { api } from '../../../core/api.js';
import { useApi } from '../../../core/useApi.js';
import type { BrandingOut, SavedBrandingOut } from '../../../core/apiTypes/index.js';

interface HomeBlogForm {
  enabled: boolean;
  count: number | string;
  style: string;
  position: string;
  heading: string;
}

const formOf = (b?: BrandingOut | SavedBrandingOut): HomeBlogForm => ({
  enabled: b?.home_blog_enabled !== false,
  count: Number(b?.home_blog_count) || 3,
  style: b?.home_blog_style === 'full' ? 'full' : 'cards',
  position: b?.home_blog_position === 'above_services' ? 'above_services' : 'below_services',
  heading: b?.home_blog_heading || '',
});

/** How the latest posts are shown on the city's main page. */
export function useHomeBlogSettings(showToast: ShowToast) {
  const branding = useApi<BrandingOut>('/api/branding', { once: true });
  const [saved, setSaved] = useState<SavedBrandingOut>();
  const [typed, setTyped] = useState<Partial<HomeBlogForm>>({});
  const [savingHomeBlog, setSavingHomeBlog] = useState(false);
  const [homeError, setHomeError] = useState<unknown>(null);

  // Held by the page and not by the tab, so that what was typed is still there after a look at another tab.
  const form = { ...formOf(saved ?? branding.data), ...typed };
  const type = (change: Partial<HomeBlogForm>) => setTyped((now) => ({ ...now, ...change }));

  const handleSaveHomeBlogSettings = async (e: FormEvent) => {
    e.preventDefault();
    setHomeError(null);
    setSavingHomeBlog(true);
    try {
      setSaved(await api<SavedBrandingOut>('/api/branding/home-text', {
        method: 'PUT',
        body: JSON.stringify({
          home_blog_enabled: form.enabled,
          home_blog_count: Math.max(1, Math.min(20, Number(form.count) || 3)),
          home_blog_style: form.style,
          home_blog_position: form.position,
          home_blog_heading: form.heading.trim(),
        }),
      }));
      setTyped({});
      showToast('Main page blog display settings saved', 'ok');
    } catch (err) {
      setHomeError(err);
    } finally {
      setSavingHomeBlog(false);
    }
  };

  return {
    homeLoaded: Boolean(saved ?? branding.data), homeLoadError: branding.error, reloadHomeBlog: branding.reload,
    homeBlogEnabled: form.enabled, setHomeBlogEnabled: (enabled: boolean) => type({ enabled }),
    homeBlogCount: form.count, setHomeBlogCount: (count: number | string) => type({ count }),
    homeBlogStyle: form.style, setHomeBlogStyle: (style: string) => type({ style }),
    homeBlogPosition: form.position, setHomeBlogPosition: (position: string) => type({ position }),
    homeBlogHeading: form.heading, setHomeBlogHeading: (heading: string) => type({ heading }),
    savingHomeBlog, handleSaveHomeBlogSettings,
    formError: homeError,
  };
}
