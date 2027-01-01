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

import React, { Suspense, lazy } from 'react';
import { useWatch } from 'react-hook-form';
import BusyButton from '../../core/BusyButton.jsx';
import ErrorBoundary, { PartMissing } from '../../core/ErrorBoundary.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import { api } from '../../core/api.js';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import type { AppForm } from '../../core/form.js';
import { changedFields } from '../../core/formFields.js';
import type { SavedBrandingOut } from '../../core/apiTypes/index.js';
import type { PublicBranding } from '../types.js';

const RichTextEditor = lazy(() => import('../../core/RichTextEditor.jsx'));

const formOf = (branding: PublicBranding) => ({
  home_heading: branding.home_heading || '',
  home_intro_body: branding.home_intro_body || '',
  home_blog_enabled: branding.home_blog_enabled !== false,
  home_blog_count: String(Number(branding.home_blog_count) || 3),
  home_blog_style: branding.home_blog_style === 'full' ? 'full' : 'cards',
  home_blog_position: branding.home_blog_position === 'above_services' ? 'above_services' : 'below_services',
  home_blog_heading: branding.home_blog_heading || '',
});

function HomeBlogSettings({ form }: { form: AppForm<ReturnType<typeof formOf>> }) {
  const shown = useWatch({ control: form.control, name: 'home_blog_enabled' });
  return (
    <div className="box-pad surface gap-below">
      <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: shown ? '.65rem' : 0, cursor: 'pointer', fontWeight: 600 }}>
        <input
          type="checkbox"
          className="fit-width"
          {...form.register('home_blog_enabled')}
        />
        <span>Show recent blog entries on main page</span>
      </label>
      {shown && (
        <div className="row">
          <div className="field input-sm">
            <label htmlFor="home-edit-blog-count">Entries (1–20)</label>
            <input
              id="home-edit-blog-count"
              type="number"
              min={1}
              max={20}
              {...form.register('home_blog_count')}
            />
          </div>
          <div className="field field-sm">
            <label htmlFor="home-edit-blog-style">Display Style</label>
            <select
              id="home-edit-blog-style"
              {...form.register('home_blog_style')}
            >
              <option value="cards">Summary Cards</option>
              <option value="full">Full Blog Entries</option>
            </select>
          </div>
          <div className="field field-sm">
            <label htmlFor="home-edit-blog-pos">Placement</label>
            <select
              id="home-edit-blog-pos"
              {...form.register('home_blog_position')}
            >
              <option value="below_services">Below Services</option>
              <option value="above_services">Above Services</option>
            </select>
          </div>
          <div className="field field-md">
            <label htmlFor="home-edit-blog-heading">Section Heading</label>
            <input
              id="home-edit-blog-heading"
              placeholder="Latest from the Blog"
              {...form.register('home_blog_heading')}
            />
          </div>
        </div>
      )}
    </div>
  );
}

export default function HomeTextDialog({ branding, setBranding, onClose }: {
  branding: PublicBranding;
  setBranding: (branding: PublicBranding) => void;
  onClose: () => void;
}) {
  const form = useAppForm({
    values: formOf(branding),
    send: (values, { opened: { home_heading, home_intro_body, home_blog_heading } }) => {
      const payload = {
        ...values,
        home_heading: values.home_heading.trim(),
        home_intro_body: values.home_intro_body.trim(),
        home_blog_count: Math.max(1, Math.min(20, Number(values.home_blog_count) || 3)),
        home_blog_heading: values.home_blog_heading.trim(),
      };
      const opened = { home_heading, home_intro_body, home_blog_heading };
      return api<SavedBrandingOut>('/api/branding/home-text', { method: 'PUT', body: JSON.stringify(changedFields(payload, opened)), opened });
    },
    done: (saved) => {
      setBranding(saved);
      onClose();
    },
  });
  const intro = useWatch({ control: form.control, name: 'home_intro_body' });
  return (
    <ModalDialog
      ariaLabelledBy="home-edit-modal-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="home-edit-modal-title">Edit Public Portal Custom Page Text</ModalHeader>
        <Form of={form}>
          <div className="field gap-below">
            <label htmlFor="home-edit-heading">Portal Welcome Heading (blank uses default)</label>
            <input
              id="home-edit-heading"
              placeholder={branding.city_title?.trim() ? `Welcome to ${branding.city_title.trim()}` : 'City Services & Community Hub'}
              {...form.register('home_heading')}
            />
          </div>
          <div className="gap-below">
            <ErrorBoundary fallback={<PartMissing />}>
              <Suspense fallback={<LoadingSkeleton variant="table" label="Loading editor…" />}>
                <RichTextEditor
                  id="home-edit-intro"
                  label="Custom Page Text (supports headings, bold, text colors, lists, callouts, and links)"
                  rows={7}
                  placeholder="Add custom announcements, City Hall welcome text, office hours, or helpful links..."
                  value={intro}
                  onChange={(next: string) => form.set('home_intro_body', next)}
                />
              </Suspense>
            </ErrorBoundary>
          </div>
          <HomeBlogSettings form={form} />
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {form.busy ? 'Saving…' : 'Save'}
            </BusyButton>
            <CloseDialogButton />
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
