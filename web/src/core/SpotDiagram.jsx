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

/** A lake, a beach and an umbrella. Only a picture: the map's description says the same in words. */
function Shore() {
  return (
    <div className="spot-shore" aria-hidden="true">
      <div className="spot-lake">Lake</div>
      <div className="spot-beach">
        <span>Beach</span>
        <svg width="44" height="44" viewBox="0 0 44 44">
          <path d="M22 10 L27 40" stroke="#475569" strokeWidth="2.5" fill="none" />
          <path d="M3 21 C4 8 16 2 26 4 C36 6 41 12 40 19 Z" fill="#b91c1c" />
          <path d="M15 19 C15 10 19 5 23 3.5 C28 6 30 11 29 18 Z" fill="#fff" />
        </svg>
      </div>
    </div>
  );
}

/**
 * A diagram of numbered spots, grouped into blocks placed on a grid.
 * Every spot is a button whose text says its state, so it never depends on colour.
 * A group with "rack" in its name is drawn as a storage rack. A description
 * saying the lake is at the top draws the shore above the spots.
 *
 * @param {object} props
 * @param {Array<any>} props.groups
 * @param {string} [props.description]
 * @param {Set<number>} [props.selected]
 * @param {(spot: any) => {text: string, kind: string, disabled?: boolean}} props.describe
 * @param {(spot: any) => void} [props.onPick]
 * @param {(group: any) => React.ReactNode} [props.groupActions]
 */
export default function SpotDiagram({ groups, description, selected, describe, onPick, groupActions }) {
  if (!groups.length) return <p className="muted">No spots have been laid out yet.</p>;
  return (
    <div className="spot-scroll" role="region" aria-label="Diagram" tabIndex={0}>
      <div className="spot-map">
        {/\blake\b[^.]*\btop\b/i.test(description || '') && <Shore />}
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
    </div>
  );
}
