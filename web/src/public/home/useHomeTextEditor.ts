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

import { changedFields } from '../../core/formFields.js';
import { useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../../core/api.js';
import type { PublicBranding } from '../types.js';
import type { SavedBrandingOut } from '../../core/apiTypes/index.js';

export type HomeTextEditor = ReturnType<typeof useHomeTextEditor>;

/** The drafts behind the "Edit Page Text" dialog. */
export default function useHomeTextEditor(branding: PublicBranding, setBranding: (branding: PublicBranding) => void) {
  const [homeEditOpen, setHomeEditOpen] = useState(false);
  const [homeHeadingDraft, setHomeHeadingDraft] = useState('');
  const [homeIntroDraft, setHomeIntroDraft] = useState('');
  const [homeBlogEnabledDraft, setHomeBlogEnabledDraft] = useState(true);
  const [homeBlogCountDraft, setHomeBlogCountDraft] = useState<number | string>(3);
  const [homeBlogStyleDraft, setHomeBlogStyleDraft] = useState('cards');
  const [homeBlogPositionDraft, setHomeBlogPositionDraft] = useState('below_services');
  const [homeBlogHeadingDraft, setHomeBlogHeadingDraft] = useState('');
  const [homeEditBusy, setHomeEditBusy] = useState(false);
  const [homeEditErr, setHomeEditErr] = useState('');
  const [opened, setOpened] = useState({});

  function openHomeEditor() {
    setHomeEditErr('');
    setOpened({ home_heading: branding.home_heading || '', home_intro_body: branding.home_intro_body || '', home_blog_heading: branding.home_blog_heading || '' });
    setHomeHeadingDraft(branding.home_heading || '');
    setHomeIntroDraft(branding.home_intro_body || '');
    setHomeBlogEnabledDraft(branding.home_blog_enabled !== false);
    setHomeBlogCountDraft(Number(branding.home_blog_count) || 3);
    setHomeBlogStyleDraft(branding.home_blog_style === 'full' ? 'full' : 'cards');
    setHomeBlogPositionDraft(branding.home_blog_position === 'above_services' ? 'above_services' : 'below_services');
    setHomeBlogHeadingDraft(branding.home_blog_heading || '');
    setHomeEditOpen(true);
  }

  async function saveHomeText(e: FormEvent) {
    e.preventDefault();
    setHomeEditBusy(true);
    setHomeEditErr('');
    try {
      const payload = {
        home_heading: homeHeadingDraft.trim(),
        home_intro_body: homeIntroDraft.trim(),
        home_blog_enabled: homeBlogEnabledDraft,
        home_blog_count: Math.max(1, Math.min(20, Number(homeBlogCountDraft) || 3)),
        home_blog_style: homeBlogStyleDraft,
        home_blog_position: homeBlogPositionDraft,
        home_blog_heading: homeBlogHeadingDraft.trim(),
      };
      setBranding(await api<SavedBrandingOut>('/api/branding/home-text', {
        method: 'PUT', body: JSON.stringify(changedFields(payload, opened)), opened,
      }));
      setHomeEditOpen(false);
    } catch (err) {
      setHomeEditErr(err instanceof Error ? err.message : '');
    } finally {
      setHomeEditBusy(false);
    }
  }

  return {
    homeEditOpen, setHomeEditOpen, homeHeadingDraft, setHomeHeadingDraft, homeIntroDraft, setHomeIntroDraft,
    homeBlogEnabledDraft, setHomeBlogEnabledDraft, homeBlogCountDraft, setHomeBlogCountDraft,
    homeBlogStyleDraft, setHomeBlogStyleDraft, homeBlogPositionDraft, setHomeBlogPositionDraft,
    homeBlogHeadingDraft, setHomeBlogHeadingDraft, homeEditBusy, homeEditErr, openHomeEditor, saveHomeText,
  };
}
