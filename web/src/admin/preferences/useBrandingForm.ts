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

import { useEffect, useRef, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { useRecordEdits } from '../../core/recordForm.js';
import { applyTheme } from '../../core/theme.js';
import { useApi } from '../../core/useApi.js';
import { changedSettings, formFromBranding, themeOf } from './settings.js';
import { useBrandingImages } from './useBrandingImages.js';
import type { BrandingChange, BrandingForm, SetField, StatusLine } from './types.js';
import type { BrandingOut, SavedBrandingOut } from '../../core/apiTypes/index.js';

/** The general settings being edited, the city's images, and the status line they share. */
export function useBrandingForm(onBrandingChange?: (change: BrandingChange) => void) {
  const branding = useApi<BrandingOut>('/api/branding', { fallback: 'Could not load the current settings.' });
  const loaded = Boolean(branding.data);
  // `saved` is what the server has; only fields that differ from it are sent on save.
  const saved: BrandingForm = formFromBranding(branding.data ?? null);
  const edits = useRecordEdits('branding', saved, { within: '/app/preferences-general' });
  const form = edits.values;
  const setField: SetField = (key, value) => edits.setValues({ [key]: value });
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<StatusLine>({ text: '', isError: false });
  const images = useBrandingImages({ branding, cityTitle: form.city_title, setMsg, onBrandingChange });
  const { hasLogo, logoVer } = images;

  // A previewed theme that was not saved ends with the page.
  const savedTheme = useRef(loaded ? themeOf(saved) : null);
  useEffect(() => { savedTheme.current = loaded ? themeOf(saved) : null; });
  useEffect(() => () => {
    if (savedTheme.current) applyTheme(savedTheme.current);
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!loaded) return;
    const changes = changedSettings(saved, form);
    if (!Object.keys(changes).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setMsg({ text: '', isError: false });
    setSaving(true);
    try {
      const res = await api<SavedBrandingOut>('/api/branding', { method: 'PUT', body: JSON.stringify(changes), opened: edits.opened });
      const next = formFromBranding(res);
      branding.change((now) => ({ ...now, ...res }));
      edits.markSaved(form);
      applyTheme(themeOf(next));
      setMsg({ text: 'General preferences saved.', isError: false });
      onBrandingChange?.({ cityTitle: next.city_title, hasLogo, logoVer });
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    } finally {
      setSaving(false);
    }
  };

  return {
    loaded, form, setForm: edits.setValues, setField, loadError: branding.error, loadBranding: branding.reload, saving, handleSave, msg,
    timezoneInUse: branding.data?.city_timezone_effective || '', images,
  };
}
