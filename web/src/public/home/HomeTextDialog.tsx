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
import BusyButton from '../../core/BusyButton.jsx';
import ErrorBoundary, { PartMissing } from '../../core/ErrorBoundary.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import type { HomeTextEditor } from './useHomeTextEditor.js';
import type { PublicBranding } from '../types.js';

const RichTextEditor = lazy(() => import('../../core/RichTextEditor.jsx'));

function HomeBlogSettings({ editor }: { editor: HomeTextEditor }) {
  const {
    homeBlogEnabledDraft, setHomeBlogEnabledDraft, homeBlogCountDraft, setHomeBlogCountDraft,
    homeBlogStyleDraft, setHomeBlogStyleDraft, homeBlogPositionDraft, setHomeBlogPositionDraft,
    homeBlogHeadingDraft, setHomeBlogHeadingDraft,
  } = editor;
  return (
    <div className="box-pad surface gap-below">
      <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: homeBlogEnabledDraft ? '.65rem' : 0, cursor: 'pointer', fontWeight: 600 }}>
        <input
          type="checkbox"
          className="fit-width"
          checked={homeBlogEnabledDraft}
          onChange={(e) => setHomeBlogEnabledDraft(e.target.checked)}
        />
        <span>Show recent blog entries on main page</span>
      </label>
      {homeBlogEnabledDraft && (
        <div className="row">
          <div className="field input-sm">
            <label htmlFor="home-edit-blog-count">Entries (1–20)</label>
            <input
              id="home-edit-blog-count"
              type="number"
              min={1}
              max={20}
              value={homeBlogCountDraft}
              onChange={(e) => setHomeBlogCountDraft(e.target.value)}
            />
          </div>
          <div className="field field-sm">
            <label htmlFor="home-edit-blog-style">Display Style</label>
            <select
              id="home-edit-blog-style"
              value={homeBlogStyleDraft}
              onChange={(e) => setHomeBlogStyleDraft(e.target.value)}
            >
              <option value="cards">Summary Cards</option>
              <option value="full">Full Blog Entries</option>
            </select>
          </div>
          <div className="field field-sm">
            <label htmlFor="home-edit-blog-pos">Placement</label>
            <select
              id="home-edit-blog-pos"
              value={homeBlogPositionDraft}
              onChange={(e) => setHomeBlogPositionDraft(e.target.value)}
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
              value={homeBlogHeadingDraft}
              onChange={(e) => setHomeBlogHeadingDraft(e.target.value)}
            />
          </div>
        </div>
      )}
    </div>
  );
}

export default function HomeTextDialog({ editor, branding }: { editor: HomeTextEditor; branding: PublicBranding }) {
  const {
    setHomeEditOpen, homeHeadingDraft, setHomeHeadingDraft, homeIntroDraft, setHomeIntroDraft,
    homeEditBusy, homeEditErr, saveHomeText,
  } = editor;
  return (
    <ModalDialog
      ariaLabelledBy="home-edit-modal-title"
      onClose={() => setHomeEditOpen(false)}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="home-edit-modal-title" onClose={() => setHomeEditOpen(false)}>Edit Public Portal Custom Page Text</ModalHeader>
        <form onSubmit={saveHomeText}>
          <div className="field gap-below">
            <label htmlFor="home-edit-heading">Portal Welcome Heading (blank uses default)</label>
            <input
              id="home-edit-heading"
              placeholder={branding.city_title?.trim() ? `Welcome to ${branding.city_title.trim()}` : 'City Services & Community Hub'}
              value={homeHeadingDraft}
              onChange={(e) => setHomeHeadingDraft(e.target.value)}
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
                  value={homeIntroDraft}
                  onChange={setHomeIntroDraft}
                />
              </Suspense>
            </ErrorBoundary>
          </div>
          <HomeBlogSettings editor={editor} />
          {homeEditErr && <div className="error-msg gap-below" role="alert">{homeEditErr}</div>}
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={homeEditBusy}>
              {homeEditBusy ? 'Saving…' : 'Save'}
            </BusyButton>
            <button type="button" className="btn" onClick={() => setHomeEditOpen(false)}>Cancel</button>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
