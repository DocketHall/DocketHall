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
import BusyButton from '../../../core/BusyButton.jsx';

function groupBySection(items) {
  const sections = [];
  if (items?.length) {
    const map = new Map();
    for (const it of items) {
      const s = it.section || '';
      if (!map.has(s)) map.set(s, []);
      map.get(s).push(it);
    }
    for (const [secName, secItems] of map.entries()) {
      sections.push({ secName, secItems });
    }
  }
  return sections;
}

/** The source agenda's items by section, each with buttons to move or copy it here. */
export default function ImportableSections({ items, busy, importHere }) {
  return (
    <>
      {groupBySection(items).map(({ secName, secItems }) => (
        <div key={secName || '__none__'} className="surface box-pad">
          {secName && (
            <div className="between gap-below">
              <strong>Section: {secName} ({secItems.length})</strong>
              <div className="actions">
                {[false, true].map(copy => (
                  <BusyButton
                    key={String(copy)}
                    type="button"
                    className={copy ? 'btn sm' : 'btn sm primary'}
                    aria-label={`${copy ? 'Copy' : 'Move'} Section Here: ${secName}`}
                    data-focus-group={`import-section-${copy}`}
                    busy={busy}
                    onClick={() => importHere('sections/move', { section: secName, copy }, `section "${secName}"`)}
                  >
                    {copy ? 'Copy Section Here' : 'Move Section Here'}
                  </BusyButton>
                ))}
              </div>
            </div>
          )}
          {secItems.map(it => (
            <div key={it.id} className="between box-pad-sm panel">
              <span>{it.position}. {it.title}</span>
              <div className="actions">
                {[false, true].map(copy => (
                  <BusyButton
                    key={String(copy)}
                    type="button"
                    className="btn sm"
                    aria-label={`${copy ? 'Copy' : 'Move'} Here: ${it.title}`}
                    data-focus-group={`import-item-${copy}`}
                    busy={busy}
                    onClick={() => importHere(`items/${it.id}/move`, { copy }, `"${it.title}"`)}
                  >
                    {copy ? 'Copy Here' : 'Move Here'}
                  </BusyButton>
                ))}
              </div>
            </div>
          ))}
        </div>
      ))}
    </>
  );
}
