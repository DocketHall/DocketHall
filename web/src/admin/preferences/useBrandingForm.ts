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

import { openedAfterRefresh } from '../../core/recordForm.js';
import { useCallback, useEffect, useRef, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { applyTheme } from '../../core/theme.js';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { BLANK_FORM, changedSettings, formFromBranding, themeOf } from './settings.js';
import { useBrandingImages } from './useBrandingImages.js';
import type { BrandingChange, BrandingForm, BrandingAnswer, SetField, StatusLine, SavedBranding } from './types.js';

/** The general settings being edited, the city's images, and the status line they share. */
export function useBrandingForm(onBrandingChange?: (change: BrandingChange) => void) {
  // `saved` is what the server has; only fields that differ from it are sent on save.
  const [saved, setSaved] = useState<BrandingForm | null>(null);
  // What a field with unsaved typing held before: a reload changes `saved`.
  const openedRef = useRef<object>({});
  const [form, setForm] = useState(BLANK_FORM);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const latest = useRef<{ saved: BrandingForm | null; form: BrandingForm }>({ saved: null, form: BLANK_FORM });
  useEffect(() => { latest.current = { saved, form }; }, [saved, form]);
  // Compared with an untouched form, as trimming alone can make stored text look changed.
  const unsavedIn = (values: BrandingForm) => JSON.stringify(changedSettings(saved, values));
  // Boolean(saved) is checked first, so the cast holds where the result is used.
  useUnsavedChanges(Boolean(saved) && unsavedIn(form) !== unsavedIn(saved as BrandingForm), { within: '/app/preferences-general' });
  const setField: SetField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));
  const [timezoneInUse, setTimezoneInUse] = useState('');
  const [msg, setMsg] = useState<StatusLine>({ text: '', isError: false });
  const images = useBrandingImages({ cityTitle: form.city_title, setMsg, onBrandingChange });
  const { setHasLogo, setLogoLoadErr, setHasHero, setHeroLoadErr, hasLogo, logoVer } = images;

  const loadBranding = useCallback(async () => {
    try {
      const b = await api<BrandingAnswer>('/api/branding');
      const next = formFromBranding(b);
      const { saved: prevSaved, form: prevForm } = latest.current;
      // Keep edits that have not been saved yet when something else reloads the page data.
      const unsaved = prevSaved ? changedSettings(prevSaved, prevForm) : {};
      openedRef.current = prevSaved ? openedAfterRefresh(prevForm, prevSaved, openedRef.current, next) : next;
      setSaved(next);
      setForm({ ...next, ...unsaved });
      setTimezoneInUse(b.city_timezone_effective || '');
      setHasLogo(!!b.has_city_logo);
      setLogoLoadErr(false);
      setHasHero(!!b.has_hero_image);
      setHeroLoadErr(false);
      setLoadError('');
    } catch (err) {
      setLoadError((err as Error).message || 'Could not load the current settings.');
    }
  }, [setHasLogo, setLogoLoadErr, setHasHero, setHeroLoadErr]);

  useEffect(() => {
    loadBranding();
  }, [loadBranding]);

  useEffect(() => {
    const onAiAction = () => { loadBranding(); };
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadBranding]);

  // A previewed theme that was not saved ends with the page.
  useEffect(() => () => {
    if (latest.current.saved) applyTheme(themeOf(latest.current.saved));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!saved) return;
    const changes = changedSettings(saved, form);
    if (!Object.keys(changes).length) {
      setMsg({ text: 'No changes to save.', isError: false });
      return;
    }
    setMsg({ text: '', isError: false });
    setSaving(true);
    try {
      const res = await api<SavedBranding>('/api/branding', { method: 'PUT', body: JSON.stringify(changes), opened: openedRef.current });
      const next = formFromBranding(res);
      openedRef.current = next;
      setSaved(next);
      setForm(next);
      setTimezoneInUse(res.city_timezone_effective || '');
      applyTheme(themeOf(next));
      setMsg({ text: 'General preferences saved.', isError: false });
      onBrandingChange?.({ cityTitle: next.city_title, hasLogo, logoVer });
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    } finally {
      setSaving(false);
    }
  };

  return { saved, form, setForm, setField, loadError, loadBranding, saving, handleSave, msg, timezoneInUse, images };
}
