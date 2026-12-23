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

import React from 'react';
import RichTextContent from '../../../../core/RichTextContent.jsx';

export function hasCategoryHeader(c, canEdit) {
  return Boolean(c && (c.header_text || c.description || c.has_image || canEdit));
}

export default function CategoryHeader({ activeCategoryObj, canEdit, onEdit }) {
  return (
    <div className="card" style={{ marginBottom: 0, borderLeft: '4px solid var(--cd-primary)' }}>
      <div className="between" style={{ marginBottom: '.45rem' }}>
        <h2 style={{ margin: 0, fontSize: '1.12rem' }}>{activeCategoryObj.name}</h2>
        {canEdit && (
          <button
            type="button"
            className="btn sm"
            onClick={onEdit}
          >
            Edit Category &amp; Custom Text
          </button>
        )}
      </div>
      {activeCategoryObj.has_image && (
        <img
          src={`${activeCategoryObj.image_url}?v=${activeCategoryObj.updated_at || ''}`}
          alt=""
          style={{ width: '100%', maxHeight: 240, objectFit: 'cover', borderRadius: 6, marginBottom: '.75rem' }}
        />
      )}
      {activeCategoryObj.description && (
        <p className="muted" style={{ margin: '0 0 .5rem', fontSize: '.92rem' }}>{activeCategoryObj.description}</p>
      )}
      {activeCategoryObj.header_text && <RichTextContent text={activeCategoryObj.header_text} />}
    </div>
  );
}
