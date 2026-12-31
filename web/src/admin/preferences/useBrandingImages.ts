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
import type { BrandingChange, StatusLine } from './types.js';
import type { BrandingOut, SavedBrandingOut } from '../../core/apiTypes/index.js';

/** The city logo and hero banner, which are saved as soon as they are chosen. */
export function useBrandingImages({ branding, cityTitle, setMsg, onBrandingChange }: {
  branding: Loaded<BrandingOut>;
  cityTitle: string;
  setMsg: (msg: StatusLine) => void;
  onBrandingChange?: (change: BrandingChange) => void;
}) {
  const hasLogo = Boolean(branding.data?.has_city_logo);
  const hasHero = Boolean(branding.data?.has_hero_image);
  const [logoVer, setLogoVer] = useState(() => Date.now());
  const [logoLoadErr, setLogoLoadErr] = useState(false);
  const [heroVer, setHeroVer] = useState(() => Date.now());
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
      const ver = Date.now();
      showSaved({ has_city_logo: !!data.has_city_logo });
      setLogoVer(ver);
      setLogoLoadErr(false);
      setMsg({ text: 'City logo uploaded.', isError: false });
      onBrandingChange?.({ cityTitle: data.city_title ?? cityTitle, hasLogo: !!data.has_city_logo, logoVer: ver });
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
      const ver = Date.now();
      showSaved({ has_hero_image: !!data.has_hero_image });
      setHeroVer(ver);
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
      showSaved({ has_hero_image: !!saved.has_hero_image });
      setHeroVer(Date.now());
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
      const ver = Date.now();
      showSaved({ has_city_logo: !!saved.has_city_logo });
      setLogoVer(ver);
      setLogoLoadErr(false);
      setMsg({ text: 'City logo removed.', isError: false });
      onBrandingChange?.({ cityTitle: saved.city_title ?? cityTitle, hasLogo: !!saved.has_city_logo, logoVer: ver });
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    }
  };

  return {
    hasLogo, logoVer, logoLoadErr, setLogoLoadErr, hasHero, heroVer,
    heroLoadErr, setHeroLoadErr, uploadLogoFile, uploadHeroFile, handleRemoveHero, handleRemoveLogo,
  };
}

export type BrandingImages = ReturnType<typeof useBrandingImages>;
