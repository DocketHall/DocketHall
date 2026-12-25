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
import BusyButton from '../../core/BusyButton.jsx';
import type { CSSProperties, ReactNode } from 'react';
import type { DiagramGroup, DiagramSpot, MapLook } from './types.js';

/** "$40.00" from 4000. */
export function formatCents(cents: number | string) {
  return `$${((Number(cents) || 0) / 100).toFixed(2)}`;
}

/** A lake, a beach and an umbrella. */
function Shore({ where }: { where: string }) {
  return (
    <div className={`spot-shore ${where}`} role="img" aria-label={`The lake and beach are ${where} the spots.`}>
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
function Road({ where }: { where: string }) {
  return (
    <div className={`spot-road ${where}`} role="img" aria-label={`The road is ${where} the spots.`}>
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

const SCENES: Record<string, typeof Shore | undefined> = { lake: Shore, road: Road };

/**
 * A diagram of numbered spots, grouped into blocks placed on a grid.
 * Every spot is a button whose text says its state, so it never depends on colour. Its name
 * holds that text as shown, so that it can be spoken to voice control.
 * The map's settings choose a picture above and below the spots, and whether
 * the groups are drawn as storage racks.
 */
export default function SpotDiagram<S extends DiagramSpot, G extends DiagramGroup<S>>({ groups, look, selected, describe, busy = false, onPick, groupActions }: {
  groups: (G & { spots: S[] })[];
  look?: MapLook;
  selected?: Set<number>;
  describe: (spot: S) => { text: string; kind: string; disabled?: boolean };
  /** Ignore presses for now, without taking the focus away. */
  busy?: boolean;
  onPick?: (spot: S) => void;
  groupActions?: (group: G, name: string) => ReactNode;
}) {
  if (!groups.length) return <p className="muted">No spots have been laid out yet.</p>;
  const Above = SCENES[look?.scene_above ?? ''];
  const Below = SCENES[look?.scene_below ?? ''];
  const rack = look?.group_style === 'rack';
  return (
    <div className="spot-scroll" role="region" aria-label="Diagram" tabIndex={0}>
      <div className="spot-map">
        {Above && <Above where="above" />}
        <div className="spot-canvas">
          {groups.map((g, gi) => {
            const name = g.label || `Group ${gi + 1}`;
            const cols = Math.max(1, ...g.spots.map((s) => s.col));
              return (
              <div key={g.id} role="group" aria-label={name} className={`spot-group${rack ? ' rack' : ''}`} style={{ gridColumn: g.pos_col, gridRow: g.pos_row }}>
                <div className="spot-group-name">{name}</div>
                <div className="spot-grid" style={{ '--cols': cols, gridTemplateColumns: `repeat(${cols}, minmax(${rack ? '7rem' : '4.5rem'}, 1fr))` } as CSSProperties /* React's type has no custom properties */}>
                  {g.spots.map((s) => {
                    const info = describe(s);
                    const isSelected = Boolean(selected?.has(s.id));
                    return (
                      <BusyButton
                        key={s.id}
                        busy={busy}
                        className={`spot ${info.kind}${isSelected ? ' selected' : ''}`}
                        style={{ gridColumn: s.col, gridRow: s.row }}
                        disabled={!onPick || info.disabled}
                        aria-pressed={selected ? isSelected : undefined}
                        aria-label={`Spot ${s.label} ${isSelected ? 'selected' : info.text}, ${name}`}
                        onClick={() => onPick?.(s)}
                      >
                        <strong>{s.label}</strong>{' '}
                        <span>{isSelected ? 'selected' : info.text}</span>
                      </BusyButton>
                    );
                  })}
                </div>
                {groupActions?.(g, name)}
              </div>
            );
          })}
        </div>
        {Below && <Below where="below" />}
      </div>
    </div>
  );
}
