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
  <div style={{ minWidth: 0 }}>
    <strong style={{ fontSize: '.9rem', display: 'block' }}>Staff Assistant</strong>
  </div>
  <div style={{ display: 'flex', alignItems: 'center', gap: '.3rem', flexShrink: 0 }}>
    <button
      type="button"
      className="btn sm"
      onClick={() => {
        setPos(null);
        setDockSide((s) => (s === 'right' ? 'left' : 'right'));
      }}
      title={dockSide === 'right' ? 'Dock window on left' : 'Dock window on right'}
      aria-label={dockSide === 'right' ? 'Dock Left: Staff Assistant' : 'Dock Right: Staff Assistant'}
      style={{ fontSize: '.74rem' }}
    >
      {dockSide === 'right' ? 'Dock Left' : 'Dock Right'}
    </button>
    {pos && (
      <button
        type="button"
        className="btn sm"
        onClick={() => { setPos(null); inputRef.current?.focus(); }}
        title="Reset window position"
        aria-label="Reset Staff Assistant window position"
        style={{ fontSize: '.74rem' }}
      >
        Reset
      </button>
    )}
    {hasMessages && (
      <button
        type="button"
        className="btn sm"
        onClick={() => { onClear(); inputRef.current?.focus(); }}
        title="Clear chat"
        style={{ fontSize: '.74rem' }}
      >
        Clear
      </button>
    )}
    <button
      ref={minimizeBtnRef}
      type="button"
      className="btn sm"
      onClick={onMinimize}
      aria-label="Minimize Staff Assistant window"
      title="Minimize"
      style={{ fontSize: '.78rem', fontWeight: 700 }}
    >
      &minus;
    </button>
  </div>
</div>
  );
}
