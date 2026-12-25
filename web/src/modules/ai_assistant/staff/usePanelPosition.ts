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

import { useState, type PointerEvent as ReactPointerEvent, type RefObject } from 'react';

export type PanelPosition = ReturnType<typeof usePanelPosition>;

/** Where the floating panel sits: docked to a side, or wherever it was dragged. */
export function usePanelPosition(asideRef: RefObject<HTMLElement | null>) {
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null);
  const [dockSide, setDockSide] = useState<'left' | 'right'>('right');
  const [dragging, setDragging] = useState(false);

  function handleTitleBarPointerDown(e: ReactPointerEvent) {
    if (e.button !== 0 || (e.target as Element /* a pointer lands on an element */).closest('button')) return;
    const box = asideRef.current?.getBoundingClientRect();
    if (!box) return;
    e.preventDefault();
    const startX = e.clientX;
    const startY = e.clientY;
    const origX = box.left;
    const origY = box.top;
    setDragging(true);

    const onMove = (ev: PointerEvent) => {
      const maxX = Math.max(8, window.innerWidth - box.width - 8);
      const maxY = Math.max(8, window.innerHeight - box.height - 8);
      const nx = Math.min(Math.max(8, origX + (ev.clientX - startX)), maxX);
      const ny = Math.min(Math.max(8, origY + (ev.clientY - startY)), maxY);
      setPos({ x: nx, y: ny });
    };

    const onUp = () => {
      setDragging(false);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
    };

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

  return { pos, setPos, dockSide, setDockSide, dragging, handleTitleBarPointerDown };
}
