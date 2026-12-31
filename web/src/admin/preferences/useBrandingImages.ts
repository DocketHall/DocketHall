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

import { useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import type { Loaded } from '../../core/loaded.js';
import type { StatusLine } from './types.js';
import type { BrandingOut, SavedBrandingOut } from '../../core/apiTypes/index.js';

/** The city logo and hero banner, which are saved as soon as they are chosen. */
export function useBrandingImages({ branding, setMsg }: {
  branding: Loaded<BrandingOut>;
  setMsg: (msg: StatusLine) => void;
}) {
  const hasLogo = Boolean(branding.data?.has_city_logo);
  const hasHero = Boolean(branding.data?.has_hero_image);
  const [logoLoadErr, setLogoLoadErr] = useState(false);
  const [heroLoadErr, setHeroLoadErr] = useState(false);

  const showSaved = (images: Partial<BrandingOut>) => branding.change((now) => ({ ...now, ...images }));

  const uploadLogoFile = async (file: File | undefined) => {
    if (!file) return;
    if (hasLogo && !(await confirmAction({
      title: 'Replace the city logo?',
      message: 'The picture that is there now is deleted. To go back to it, you need to upload it again.',
      confirmLabel: 'Replace',
      danger: true,
    }))) return;
    setMsg({ text: 'Uploading logo...', isError: false });
    try {
      const fd = new FormData();
      fd.append('file', file);
      const data = await api<SavedBrandingOut>('/api/branding/logo', { method: 'POST', body: fd });
      showSaved({ has_city_logo: data.has_city_logo, logo_version: data.logo_version });
      setLogoLoadErr(false);
      setMsg({ text: 'City logo uploaded.', isError: false });
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    }
  };

  const uploadHeroFile = async (file: File | undefined) => {
    if (!file) return;
    if (hasHero && !(await confirmAction({
      title: 'Replace the hero banner image?',
      message: 'The picture that is there now is deleted. To go back to it, you need to upload it again.',
      confirmLabel: 'Replace',
      danger: true,
    }))) return;
    setMsg({ text: 'Uploading hero banner...', isError: false });
    try {
      const fd = new FormData();
      fd.append('file', file);
      const data = await api<SavedBrandingOut>('/api/branding/hero', { method: 'POST', body: fd });
      showSaved({ has_hero_image: data.has_hero_image, hero_version: data.hero_version });
      setHeroLoadErr(false);
      setMsg({ text: 'Hero banner image uploaded.', isError: false });
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    }
  };

  const handleRemoveHero = async () => {
    if (!(await confirmAction({ title: 'Remove the hero banner image?', message: 'You will need to upload it again to restore it.', confirmLabel: 'Remove', danger: true }))) return;
    setMsg({ text: '', isError: false });
    try {
      const saved = await api<SavedBrandingOut>('/api/branding/hero', { method: 'DELETE' });
      showSaved({ has_hero_image: saved.has_hero_image, hero_version: saved.hero_version });
      setHeroLoadErr(false);
      setMsg({ text: 'Hero banner image removed.', isError: false });
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    }
  };

  const handleRemoveLogo = async () => {
    if (!(await confirmAction({ title: 'Remove the city logo?', message: 'You will need to upload it again to restore it.', confirmLabel: 'Remove', danger: true }))) return;
    setMsg({ text: '', isError: false });
    try {
      const saved = await api<SavedBrandingOut>('/api/branding/logo', { method: 'DELETE' });
      showSaved({ has_city_logo: saved.has_city_logo, logo_version: saved.logo_version });
      setLogoLoadErr(false);
      setMsg({ text: 'City logo removed.', isError: false });
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    }
  };

  return {
    hasLogo, logoVersion: branding.data?.logo_version, logoLoadErr, setLogoLoadErr, hasHero, heroVersion: branding.data?.hero_version,
    heroLoadErr, setHeroLoadErr, uploadLogoFile, uploadHeroFile, handleRemoveHero, handleRemoveLogo,
  };
}

export type BrandingImages = ReturnType<typeof useBrandingImages>;
