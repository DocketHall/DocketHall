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
import RichTextContent from '../../../core/RichTextContent.jsx';

export function hasCategoryHeader(c, canEdit) {
  return Boolean(c && (c.header_text || c.description || c.has_image || canEdit));
}

export default function CategoryHeader({ activeCategoryObj, canEdit, onEdit }) {
  return (
    <div className="card u-margin-bottom-0 u-border-left-4px-solid-primary">
      <div className="between u-margin-bottom-0p45rem">
        <h2 className="u-margin-0 u-font-size-1p12rem">{activeCategoryObj.name}</h2>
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
          className="u-width-100pct u-max-height-240px u-object-fit-cover u-border-radius-6px u-margin-bottom-0p75rem"
        />
      )}
      {activeCategoryObj.description && (
        <p className="muted u-margin-0-0-0p5rem u-font-size-0p92rem">{activeCategoryObj.description}</p>
      )}
      {activeCategoryObj.header_text && <RichTextContent text={activeCategoryObj.header_text} />}
    </div>
  );
}
