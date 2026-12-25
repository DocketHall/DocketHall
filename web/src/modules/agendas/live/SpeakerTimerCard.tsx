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
import SpeakerQueuePanel from '../SpeakerQueuePanel.jsx';
import useSpeakerTimer from './useSpeakerTimer.js';
import type { AgendaItem } from '../types.js';

function formatClock(sec: number) {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`;
}

interface SpeakerTimerCardProps {
  agendaId: number;
  items: AgendaItem[];
}

export default function SpeakerTimerCard({ agendaId, items }: SpeakerTimerCardProps) {
  const {
    durationSec, remainingSec, timerRunning, speakerName, setSpeakerName,
    setDurationPreset, toggleTimer, resetTimer, callSpeaker,
  } = useSpeakerTimer();
  return (
    <div className="card flush-bottom">
      <div className="between wraps-row">
        <h3 className="flush">Public Comment Speaker Timer</h3>
        <div className="inline-group">
          {[120, 180, 300].map((s) => (
            <button
              key={s}
              type="button"
              aria-pressed={durationSec === s}
              className={`btn sm${durationSec === s ? ' active' : ''}`}
              onClick={() => setDurationPreset(s)}
            >
              {s / 60}m
            </button>
          ))}
        </div>
      </div>
      <div className="row inline-row">
        <div
          style={{
            fontSize: '2rem',
            fontWeight: 700,
            fontVariantNumeric: 'tabular-nums',
            padding: '.35rem .85rem',
            borderRadius: 8,
            background: remainingSec === 0 ? 'var(--cd-red-100)' : (remainingSec <= 30 ? 'var(--cd-amber-100)' : 'var(--cd-slate-100)'),
            color: remainingSec === 0 ? 'var(--cd-red-700)' : (remainingSec <= 30 ? 'var(--cd-amber-800)' : 'var(--cd-slate-900)'),
          }}
        >
          {formatClock(remainingSec)}
        </div>
        <span className="sr-only" role="status" aria-live="assertive">
          {remainingSec === 0 ? 'Speaker time expired' : ''}
        </span>
        <label className="labelled-field">
          <span>Speaker name (optional)</span>
          <input aria-label="Speaker name (optional)" data-no-unsaved
            placeholder="Speaker name (optional)"
            value={speakerName}
            onChange={(e) => setSpeakerName(e.target.value)}
            className="field-sm"
          />
        </label>
        <div className="actions">
          <button
            type="button"
            className="btn sm primary"
            onClick={toggleTimer}
          >
            {timerRunning ? 'Pause' : 'Start'}
          </button>
          <button
            type="button"
            className="btn sm"
            onClick={resetTimer}
          >
            Reset
          </button>
        </div>
      </div>
      <SpeakerQueuePanel
        agendaId={agendaId}
        items={items}
        onCallSpeaker={callSpeaker}
      />
    </div>
  );
}
