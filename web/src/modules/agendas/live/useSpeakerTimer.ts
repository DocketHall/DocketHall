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

import { useEffect, useState } from 'react';
import { announce } from '../../../core/announce.js';
import type { Speaker } from '../types.js';

/** The public comment countdown and who is speaking. */
export default function useSpeakerTimer() {
  const [durationSec, setDurationSec] = useState(180);
  const [remainingSec, setRemainingSec] = useState(180);
  const [timerRunning, setTimerRunning] = useState(false);
  const [speakerName, setSpeakerName] = useState('');

  useEffect(() => {
    if (timerRunning && remainingSec === 30) announce('30 seconds remaining', { assertive: true });
  }, [timerRunning, remainingSec]);

  useEffect(() => {
    if (!timerRunning) return undefined;
    const t = setInterval(() => {
      setRemainingSec((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => clearInterval(t);
  }, [timerRunning]);

  useEffect(() => {
    if (timerRunning && remainingSec <= 0) {
      setTimerRunning(false);
    }
  }, [timerRunning, remainingSec]);

  const setDurationPreset = (secs: number) => {
    setTimerRunning(false);
    setDurationSec(secs);
    setRemainingSec(secs);
  };
  const toggleTimer = () => {
    if (remainingSec === 0) setRemainingSec(durationSec);
    setTimerRunning((v) => !v);
  };
  const resetTimer = () => {
    setTimerRunning(false);
    setRemainingSec(durationSec);
  };
  const callSpeaker = (sp: Speaker) => {
    setSpeakerName(sp.speaker_name);
    const sec = sp.speaking_seconds || 180;
    setDurationSec(sec);
    setRemainingSec(sec);
    setTimerRunning(true);
    announce(`Now speaking: ${sp.speaker_name}`);
  };

  return {
    durationSec, remainingSec, timerRunning, speakerName, setSpeakerName,
    setDurationPreset, toggleTimer, resetTimer, callSpeaker,
  };
}
