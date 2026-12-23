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

/** "$40.00" from 4000. */
export function formatCents(cents) {
  return `$${((Number(cents) || 0) / 100).toFixed(2)}`;
}

/**
 * A diagram of numbered spots, grouped into blocks placed on a grid.
 * Every spot is a button whose text says its state, so it never depends on colour.
 * A group with "rack" in its name is drawn as a storage rack.
 *
 * @param {object} props
 * @param {Array<any>} props.groups
 * @param {Set<number>} [props.selected]
 * @param {(spot: any) => {text: string, kind: string, disabled?: boolean}} props.describe
 * @param {(spot: any) => void} [props.onPick]
 * @param {(group: any) => React.ReactNode} [props.groupActions]
 */
export default function SpotDiagram({ groups, selected, describe, onPick, groupActions }) {
  if (!groups.length) return <p className="muted">No spots have been laid out yet.</p>;
  return (
    <div className="spot-scroll" role="region" aria-label="Diagram" tabIndex={0}>
      <div className="spot-canvas">
        {groups.map((g, gi) => {
          const name = g.label || `Group ${gi + 1}`;
          const cols = Math.max(1, ...g.spots.map((s) => s.col));
          const rack = /\brack/i.test(name);
          return (
            <div key={g.id} role="group" aria-label={name} className={`spot-group${rack ? ' rack' : ''}`} style={{ gridColumn: g.pos_col, gridRow: g.pos_row }}>
              <div className="spot-group-name">{name}</div>
              <div className="spot-grid" style={/** @type {React.CSSProperties} */ ({ '--cols': cols, gridTemplateColumns: `repeat(${cols}, minmax(${rack ? '7rem' : '4.5rem'}, 1fr))` })}>
                {g.spots.map((s) => {
                  const info = describe(s);
                  const isSelected = Boolean(selected?.has(s.id));
                  return (
                    <button
                      key={s.id}
                      type="button"
                      className={`spot ${info.kind}${isSelected ? ' selected' : ''}`}
                      style={{ gridColumn: s.col, gridRow: s.row }}
                      disabled={!onPick || info.disabled}
                      aria-pressed={selected ? isSelected : undefined}
                      aria-label={`Spot ${s.label}, ${name}, ${isSelected ? 'selected' : info.text}`}
                      onClick={() => onPick?.(s)}
                    >
                      <strong>{s.label}</strong>
                      <span>{isSelected ? 'selected' : info.text}</span>
                    </button>
                  );
                })}
              </div>
              {groupActions?.(g)}
            </div>
          );
        })}
      </div>
    </div>
  );
}
