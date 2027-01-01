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

export interface BrandingImageProps {
  branding: Loaded<BrandingOut>;
  setMsg: (msg: StatusLine) => void;
}

interface Picture extends BrandingImageProps {
  path: string;
  /** As in "City logo uploaded." and "Remove the city logo?". */
  name: string;
  uploading: string;
  /** What a save answers about this picture. */
  savedPart: (answer: SavedBrandingOut) => Partial<BrandingOut>;
}

/** One of the city's pictures, which is saved as soon as it is chosen. */
function useBrandingImage({ branding, setMsg, path, name, uploading, savedPart, saved }: Picture & { saved: boolean }) {
  const [broken, setBroken] = useState(false);
  const say = (what: string) => setMsg({ text: `${name[0].toUpperCase()}${name.slice(1)} ${what}.`, isError: false });

  const send = async (options: RequestInit) => {
    try {
      const answer = await api<SavedBrandingOut>(path, options);
      branding.change((now) => ({ ...now, ...savedPart(answer) }));
      setBroken(false);
      say(options.method === 'DELETE' ? 'removed' : 'uploaded');
    } catch (err) {
      setMsg({ text: (err as Error).message, isError: true });
    }
  };

  const upload = async (file: File | undefined) => {
    if (!file) return;
    if (saved && !(await confirmAction({
      title: `Replace the ${name}?`,
      message: 'The picture that is there now is deleted. To go back to it, you need to upload it again.',
      confirmLabel: 'Replace',
      danger: true,
    }))) return;
    setMsg({ text: uploading, isError: false });
    const body = new FormData();
    body.append('file', file);
    await send({ method: 'POST', body });
  };

  const remove = async () => {
    if (!(await confirmAction({ title: `Remove the ${name}?`, message: 'You will need to upload it again to restore it.', confirmLabel: 'Remove', danger: true }))) return;
    setMsg({ text: '', isError: false });
    await send({ method: 'DELETE' });
  };

  return { saved, broken, setBroken, upload, remove };
}

export const useCityLogo = (props: BrandingImageProps) => useBrandingImage({
  ...props,
  path: '/api/branding/logo',
  name: 'city logo',
  uploading: 'Uploading logo...',
  saved: Boolean(props.branding.data?.has_city_logo),
  savedPart: ({ has_city_logo, logo_version }) => ({ has_city_logo, logo_version }),
});

export const useHeroImage = (props: BrandingImageProps) => useBrandingImage({
  ...props,
  path: '/api/branding/hero',
  name: 'hero banner image',
  uploading: 'Uploading hero banner...',
  saved: Boolean(props.branding.data?.has_hero_image),
  savedPart: ({ has_hero_image, hero_version }) => ({ has_hero_image, hero_version }),
});
