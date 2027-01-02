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

import type { LiveBoard, VoteTally } from '../types.js';

export function voteStyle(vote: string) {
  const v = String(vote || '').toLowerCase();
  if (v === 'aye') return { bg: 'var(--cd-green-100)', color: 'var(--cd-green-800)', border: 'var(--cd-green-600)', label: 'AYE' };
  if (v === 'nay') return { bg: 'var(--cd-red-100)', color: 'var(--cd-red-800)', border: 'var(--cd-red-600)', label: 'NAY' };
  if (v === 'abstain') return { bg: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)', border: 'var(--cd-amber-600)', label: 'ABSTAIN' };
  if (v === 'absent') return { bg: 'var(--cd-slate-700)', color: 'var(--cd-slate-100)', border: 'var(--cd-slate-400)', label: 'ABSENT' };
  return { bg: 'var(--cd-slate-800)', color: 'var(--cd-slate-200)', border: 'var(--cd-slate-400)', label: 'PENDING' };
}

export function snapshot(board: LiveBoard) {
  const item = board.active_item;
  const votes: Record<string, string> = {};
  for (const rc of item?.minutes_roll_call || []) votes[rc.member] = voteStyle(rc.vote).label.toLowerCase();
  const tally: Partial<VoteTally> = item?.tally || {};
  return {
    item: item ? `${item.position}|${item.title}` : '',
    label: item ? `item ${item.position}: ${item.title}` : '',
    votes,
    tally: `${tally.aye || 0} aye, ${tally.nay || 0} nay, ${tally.abstain || 0} abstain`,
    speaker: board.active_speaker?.speaker_name || '',
    vote: item?.minutes_vote || '',
    motions: (item?.motions ?? []).map((m) => [`Further motion: ${m.motion}.`, m.minutes_action && `${m.minutes_action}.`, m.minutes_vote && `${m.minutes_vote}.`].filter(Boolean).join(' ')),
  };
}

type Snapshot = ReturnType<typeof snapshot>;

export function describeChanges(prev: Snapshot | null, next: Snapshot) {
  if (!prev) return '';
  const parts: string[] = [];
  const moved = prev.item !== next.item;
  if (moved && next.label) parts.push(`Now on ${next.label}.`);
  if (!moved) {
    for (const [member, vote] of Object.entries(next.votes)) {
      if (vote !== 'pending' && prev.votes[member] !== vote) parts.push(`${member} voted ${vote}.`);
    }
    if (prev.tally !== next.tally) parts.push(`Tally: ${next.tally}.`);
    if (next.vote && prev.vote !== next.vote) parts.push(`Result: ${next.vote}.`);
    parts.push(...next.motions.filter((said) => !prev.motions.includes(said)));
  }
  if (next.speaker && prev.speaker !== next.speaker) parts.push(`Now speaking: ${next.speaker}.`);
  return parts.join(' ');
}
