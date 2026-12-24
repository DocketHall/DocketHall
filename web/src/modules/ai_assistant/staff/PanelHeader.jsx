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

export default function PanelHeader({ position, inputRef, minimizeBtnRef, hasMessages, onClear, onMinimize }) {
  const { pos, setPos, dockSide, setDockSide, dragging, handleTitleBarPointerDown } = position;
  return (
<div
  onPointerDown={handleTitleBarPointerDown}
  style={{
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: '.5rem',
    padding: '.55rem .8rem',
    background: 'var(--cd-navy)',
    color: 'var(--cd-white)',
    cursor: dragging ? 'grabbing' : 'grab',
    userSelect: 'none',
    touchAction: 'none',
  }}
>
  <div className="u-minw-0">
    <strong className="u-fs-90 u-block">Staff Assistant</strong>
  </div>
  <div className="u-display-flex u-items-center u-gap-25 u-shrink-0">
    <button
      type="button"
      className="btn sm u-fs-75"
      onClick={() => {
        setPos(null);
        setDockSide((s) => (s === 'right' ? 'left' : 'right'));
      }}
      title={dockSide === 'right' ? 'Dock window on left' : 'Dock window on right'}
      aria-label={dockSide === 'right' ? 'Dock Left: Staff Assistant' : 'Dock Right: Staff Assistant'}
    >
      {dockSide === 'right' ? 'Dock Left' : 'Dock Right'}
    </button>
    {pos && (
      <button
        type="button"
        className="btn sm u-fs-75"
        onClick={() => { setPos(null); inputRef.current?.focus(); }}
        title="Reset window position"
        aria-label="Reset Staff Assistant window position"
      >
        Reset
      </button>
    )}
    {hasMessages && (
      <button
        type="button"
        className="btn sm u-fs-75"
        onClick={() => { onClear(); inputRef.current?.focus(); }}
        title="Clear chat"
      >
        Clear
      </button>
    )}
    <button
      ref={minimizeBtnRef}
      type="button"
      className="btn sm u-fs-80 u-fw-700"
      onClick={onMinimize}
      aria-label="Minimize Staff Assistant window"
      title="Minimize"
    >
      &minus;
    </button>
  </div>
</div>
  );
}
