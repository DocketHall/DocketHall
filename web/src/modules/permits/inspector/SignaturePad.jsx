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

import { useEffect, useRef, useState } from 'react';
import { announce } from '../../../core/announce.js';
import BusyButton from '../../../core/BusyButton.jsx';

export default function SignaturePad({ value, onChange }) {
  const canvasRef = useRef(null);
  const drawingRef = useRef(false);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (value) {
      const img = new Image();
      img.onload = () => ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      img.src = value;
    }
  }, [value]);

  function getPoint(e) {
    const canvas = canvasRef.current;
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - rect.left) / rect.width) * canvas.width,
      y: ((e.clientY - rect.top) / rect.height) * canvas.height,
    };
  }

  function handleDown(e) {
    e.preventDefault();
    const canvas = canvasRef.current;
    canvas.setPointerCapture?.(e.pointerId);
    const ctx = canvas.getContext('2d');
    const pt = getPoint(e);
    ctx.strokeStyle = '#0f172a';
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(pt.x, pt.y);
    drawingRef.current = true;
  }

  function handleMove(e) {
    if (!drawingRef.current) return;
    e.preventDefault();
    const ctx = canvasRef.current.getContext('2d');
    const pt = getPoint(e);
    ctx.lineTo(pt.x, pt.y);
    ctx.stroke();
  }

  function handleUp() {
    if (!drawingRef.current) return;
    drawingRef.current = false;
    const drawn = canvasRef.current.toDataURL('image/png');
    setMade({ how: 'drawn', value: drawn });
    onChange(drawn);
  }

  const [typedName, setTypedName] = useState('');
  // What the current signature is, for people who cannot see the canvas.
  const [made, setMade] = useState(null); // { how: 'typed' | 'drawn', name, value }
  let state = 'empty';
  if (value) {
    if (made?.value !== value) state = 'saved';
    else state = made.how === 'typed' ? `signed as ${made.name}` : 'drawn';
  }

  function clearPad() {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    setTypedName('');
    setMade(null);
    onChange('');
    announce('Signature cleared');
  }

  function applyTypedSignature() {
    const label = typedName.trim();
    if (!label) return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = '#0f172a';
    ctx.font = 'italic 30px Georgia, serif';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, 20, canvas.height / 2);
    const typed = canvas.toDataURL('image/png');
    setMade({ how: 'typed', name: label, value: typed });
    onChange(typed);
    announce(`Signature applied: signed as ${label}`);
  }

  return (
    <div>
      <div className="between" style={{ marginBottom: '.35rem' }}>
        <span className="muted" style={{ fontSize: '.82rem' }}>Inspector / Site Signature (draw or type below)</span>
        <button type="button" className="btn sm" onClick={clearPad}>Clear</button>
      </div>
      <canvas
        ref={canvasRef}
        role="img"
        aria-label={`Signature: ${state}`}
        width={480}
        height={130}
        onPointerDown={handleDown}
        onPointerMove={handleMove}
        onPointerUp={handleUp}
        onPointerCancel={handleUp}
        style={{
          width: '100%',
          maxWidth: 480,
          height: 130,
          border: '1px solid var(--cd-slate-500)',
          borderRadius: 6,
          background: 'var(--cd-white)',
          touchAction: 'none',
          display: 'block',
        }}
      />
      <label htmlFor="field-typed-signature" style={{ display: 'block', marginTop: '.4rem', fontSize: '.82rem' }}>Type full name to sign</label>
      <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap', maxWidth: 480 }}>
        <input
          id="field-typed-signature"
          type="text"
          style={{ flex: '1 1 12rem', minWidth: 0 }}
          value={typedName}
          onChange={(e) => setTypedName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              applyTypedSignature();
            }
          }}
        />
        <BusyButton type="button" className="btn sm" onClick={applyTypedSignature} unavailable={!typedName.trim()}>
          Apply Typed Signature
        </BusyButton>
      </div>
    </div>
  );
}
