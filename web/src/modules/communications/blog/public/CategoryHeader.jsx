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
    <div className="card u-mb-0 u-border-left-4px-solid-primary">
      <div className="between u-mb-50">
        <h2 className="u-m-0 u-fs-110">{activeCategoryObj.name}</h2>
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
          className="u-w-full u-maxh-240px u-object-fit-cover u-radius-6px u-mb-75"
        />
      )}
      {activeCategoryObj.description && (
        <p className="muted u-m-0-0-p5rem u-fs-90">{activeCategoryObj.description}</p>
      )}
      {activeCategoryObj.header_text && <RichTextContent text={activeCategoryObj.header_text} />}
    </div>
  );
}
