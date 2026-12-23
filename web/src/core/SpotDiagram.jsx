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

const LAKE_AT_TOP = /[^.!?]*\blake\b[^.!?]*\btop\b[^.!?]*[.!?]?/i;

/** The description without the sentence that the lake and road pictures stand for. */
export const withoutLakeNote = (description) => String(description || '').replace(LAKE_AT_TOP, '').trim();

/** A lake, a beach and an umbrella. */
function Shore() {
  return (
    <div className="spot-shore" role="img" aria-label="The lake and beach are above the spots.">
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

/** A road with a car towing a kayak on a trailer. */
function Road() {
  return (
    <div className="spot-road" role="img" aria-label="The road is below the spots.">
      <svg width="190" height="52" viewBox="0 0 190 52" aria-hidden="true">
        {/* trailer and kayak */}
        <path d="M4 22 Q40 8 84 22 Q44 32 4 22 Z" fill="#f97316" stroke="#fff" strokeWidth="1.5" />
        <path d="M18 31 H74 L96 36" stroke="#e2e8f0" strokeWidth="3" fill="none" />
        <path d="M30 31 V26 M58 31 V27" stroke="#e2e8f0" strokeWidth="2" />
        {/* car */}
        <path d="M96 40 V30 Q97 26 104 25 L118 24 L128 12 Q130 10 134 10 H155 Q159 10 162 14 L170 24 L181 27 Q185 28 185 33 V40 Z" fill="#2563eb" stroke="#fff" strokeWidth="1.5" />
        <path d="M124 24 L132 14 H143 V24 Z M147 14 H156 L164 24 H147 Z" fill="#dbeafe" />
        {[46, 114, 166].map((x) => (
          <g key={x}>
            <circle cx={x} cy="40" r="8" fill="#111827" stroke="#fff" strokeWidth="1.5" />
            <circle cx={x} cy="40" r="3" fill="#cbd5e1" />
          </g>
        ))}
      </svg>
      <span>Road</span>
    </div>
  );
}

/**
 * A diagram of numbered spots, grouped into blocks placed on a grid.
 * Every spot is a button whose text says its state, so it never depends on colour.
 * A group with "rack" in its name is drawn as a storage rack. A description
 * saying the lake is at the top draws the shore above the spots and the road below.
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
  const lakeside = LAKE_AT_TOP.test(description || '');
  return (
    <div className="spot-scroll" role="region" aria-label="Diagram" tabIndex={0}>
      <div className="spot-map">
        {lakeside && <Shore />}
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
        {lakeside && <Road />}
      </div>
    </div>
  );
}
