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
import Tag from '../../../core/Tag.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import type { AgendaItem } from '../types.js';

interface CurrentItemCardProps {
  item: AgendaItem | null;
  idx: number;
  itemCount: number;
}

export default function CurrentItemCard({ item, idx, itemCount }: CurrentItemCardProps) {
  return (
    <div className="card flush-bottom">
      {!item ? (
        <EmptyState>No agenda items yet. Add items in Edit Items &amp; Documents.</EmptyState>
      ) : (
        <>
          <div className="between wraps-row">
            <Tag>{item.section || 'Agenda Item'}</Tag>
            <span className="muted small-text">Item {idx + 1} of {itemCount}</span>
          </div>
          <h2 className="flush-top gap-below-sm">{item.position}. {item.title}</h2>
          {item.presenter && <p className="flush-top gap-below-sm"><strong>Presenter:</strong> {item.presenter}</p>}
          {item.recommended_motion && (
            <p className="flush-top gap-below-sm surface box-pad">
              <strong>Recommended Motion:</strong> {item.recommended_motion}
            </p>
          )}
          {item.fiscal_impact && <p className="flush-top gap-below-sm"><strong>Fiscal Impact:</strong> {item.fiscal_impact}</p>}
          {item.description && <p className="muted gap-above-sm flush-bottom keep-lines">{item.description}</p>}
          {(item.documents || []).length > 0 && (
            <div className="divided">
              <strong className="small-text">Attachments ({item.documents.length}):</strong>
              <ul className="indented-list small-text">
                {item.documents.map((d) => (
                  <li key={d.id}>{d.title} <span className="muted">[{d.doc_type}]</span></li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </div>

  );
}
