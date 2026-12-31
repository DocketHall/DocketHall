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

import { useCallback, useState, type FormEvent } from 'react';
import type { ShowToast } from '../../../core/toast.jsx';
import { api } from '../../../core/api.js';
import { useLoad } from '../../../core/useLoad.js';
import type { BrandingOut, SavedBrandingOut } from '../../../core/apiTypes/index.js';

/** How the latest posts are shown on the city's main page. */
export function useHomeBlogSettings(showToast: ShowToast) {
  const [homeBlogEnabled, setHomeBlogEnabled] = useState(true);
  const [homeBlogCount, setHomeBlogCount] = useState<number | string>(3);
  const [homeBlogStyle, setHomeBlogStyle] = useState('cards');
  const [homeBlogPosition, setHomeBlogPosition] = useState('below_services');
  const [homeBlogHeading, setHomeBlogHeading] = useState('');
  const [savingHomeBlog, setSavingHomeBlog] = useState(false);
  const [homeError, setHomeError] = useState<unknown>(null);

  const load = useCallback(async () => {
    const b = await api<BrandingOut>('/api/branding');
    setHomeBlogEnabled(b?.home_blog_enabled !== false);
    setHomeBlogCount(Number(b?.home_blog_count) || 3);
    setHomeBlogStyle(b?.home_blog_style === 'full' ? 'full' : 'cards');
    setHomeBlogPosition(b?.home_blog_position === 'above_services' ? 'above_services' : 'below_services');
    setHomeBlogHeading(b?.home_blog_heading || '');
  }, []);
  const { loadError: homeLoadError, reload: reloadHomeBlog } = useLoad(load);

  const handleSaveHomeBlogSettings = async (e: FormEvent) => {
    e.preventDefault();
    setHomeError(null);
    setSavingHomeBlog(true);
    try {
      const saved = await api<SavedBrandingOut>('/api/branding/home-text', {
        method: 'PUT',
        body: JSON.stringify({
          home_blog_enabled: homeBlogEnabled,
          home_blog_count: Math.max(1, Math.min(20, Number(homeBlogCount) || 3)),
          home_blog_style: homeBlogStyle,
          home_blog_position: homeBlogPosition,
          home_blog_heading: homeBlogHeading.trim(),
        }),
      });
      setHomeBlogEnabled(saved?.home_blog_enabled !== false);
      setHomeBlogCount(Number(saved?.home_blog_count) || 3);
      setHomeBlogStyle(saved?.home_blog_style === 'full' ? 'full' : 'cards');
      setHomeBlogPosition(saved?.home_blog_position === 'above_services' ? 'above_services' : 'below_services');
      setHomeBlogHeading(saved?.home_blog_heading || '');
      showToast('Main page blog display settings saved', 'ok');
    } catch (err) {
      setHomeError(err);
    } finally {
      setSavingHomeBlog(false);
    }
  };

  return {
    homeLoadError, reloadHomeBlog,
    homeBlogEnabled, setHomeBlogEnabled, homeBlogCount, setHomeBlogCount,
    homeBlogStyle, setHomeBlogStyle, homeBlogPosition, setHomeBlogPosition,
    homeBlogHeading, setHomeBlogHeading, savingHomeBlog, handleSaveHomeBlogSettings,
    formError: homeError,
  };
}
