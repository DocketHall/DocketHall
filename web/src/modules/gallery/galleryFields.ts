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

import { formatDate } from '../../core/api.js';
import type { AlbumFields, NewPhotoFields, Photo, PhotoFields } from './types.js';
import { cityMoment, toCityInput } from '../../core/cityTime.js';

export const EMPTY_ALBUM: AlbumFields = {
  title: '',
  description: '',
  sort_order: 0,
  is_public: true,
  allow_likes: true,
};

export const EMPTY_PHOTO_FORM: NewPhotoFields = {
  title: '',
  alt_text: '',
  caption: '',
  credit: '',
  is_published: true,
  publish_at: '',
  expires_at: '',
  set_as_cover: false,
};

/** What is missing, said in our own words beside the field. */
export const needed = (field: string, message: string) => Object.assign(new Error(message), { detail: [{ loc: [field], msg: message }] });

export function albumPayload(form: AlbumFields) {
  return {
    title: form.title.trim(),
    description: (form.description || '').trim(),
    sort_order: Number(form.sort_order) || 0,
    is_public: Boolean(form.is_public),
    allow_likes: Boolean(form.allow_likes),
  };
}

export function photoToForm(p: Photo): PhotoFields {
  return {
    title: p.title || '',
    alt_text: p.alt_text || '',
    caption: p.caption || '',
    credit: p.credit || '',
    is_published: Boolean(p.is_published),
    publish_at: toCityInput(p.publish_at),
    expires_at: (p.expires_at || '').slice(0, 10),
  };
}

export function photoPayload(form: PhotoFields) {
  return {
    title: form.title.trim(),
    alt_text: form.alt_text.trim(),
    caption: form.caption.trim(),
    credit: form.credit.trim(),
    is_published: Boolean(form.is_published),
    publish_at: form.publish_at ? cityMoment(form.publish_at).toISOString() : null,
    expires_at: form.expires_at || null,
  };
}

export function photoStatus(p: Photo) {
  if (!p.is_published) return 'Draft';
  if (p.publish_at && new Date(p.publish_at) > new Date()) return `Scheduled for ${formatDate(p.publish_at)}`;
  return 'Published';
}
