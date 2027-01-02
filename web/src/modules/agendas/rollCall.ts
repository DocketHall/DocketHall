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

import type { AgendaItem, RollCallVote } from './types.js';

const nameKey = (name: string) => String(name || '').trim().toLowerCase();

/** The minutes fields of an item, by API field name. */
export type ItemMinutes = Pick<AgendaItem, 'minutes_action' | 'minutes_motion_by' | 'minutes_second_by' | 'minutes_vote'
  | 'minutes_notes' | 'ordinance_number' | 'minutes_roll_call' | 'minutes_vote_needed'>;

/** One row per member: the roster plus anyone with a recorded vote. */
export function rollCallRows(votes: RollCallVote[] | null | undefined, members: string[] | null | undefined) {
  const rows = new Map<string, RollCallVote>();
  for (const m of members || []) {
    if (nameKey(m)) rows.set(nameKey(m), { member: m, vote: '' });
  }
  for (const v of Array.isArray(votes) ? votes : []) {
    if (nameKey(v?.member)) rows.set(nameKey(v.member), { member: v.member, vote: v.vote || '' });
  }
  return [...rows.values()];
}

function counts(votes: RollCallVote[]) {
  const n = { aye: 0, nay: 0, abstain: 0, absent: 0 };
  for (const r of votes || []) if (r.vote in n) n[r.vote as keyof typeof n] += 1; // `in` checked the key
  return n;
}

function tallyText(votes: RollCallVote[]) {
  const n = counts(votes);
  if (n.aye + n.nay + n.abstain === 0) return '';
  return [
    `${n.aye}-${n.nay}`,
    n.abstain > 0 && `${n.abstain} Abstain`,
    n.absent > 0 && `${n.absent} Absent`,
  ].filter(Boolean).join(' · ');
}

function shortTally(votes: RollCallVote[]) {
  const n = counts(votes);
  return n.abstain > 0 ? `${n.aye}-${n.nay}-${n.abstain}` : `${n.aye}-${n.nay}`;
}

function outcomeText(votes: RollCallVote[]) {
  const n = counts(votes);
  if (n.aye + n.nay === 0) return '';
  return n.aye > n.nay ? 'Passed' : 'Failed';
}

interface Outcome { minutes_vote?: string; minutes_action?: string; minutes_vote_needed?: string }

/**
 * The tally, and the outcome if `fillOutcome`, follow the votes until the clerk types something else. When the motion needs
 * more than the usual vote, the clerk says what came of it, and the server checks that.
 */
function votesChange(values: Outcome, rows: RollCallVote[], next: RollCallVote[], fillOutcome: boolean) {
  const before = rows.filter((r) => r.vote);
  const after = next.filter((r) => r.vote);
  const patch: Partial<ItemMinutes> & { minutes_roll_call: RollCallVote[] } = { minutes_roll_call: after };
  const tally = values.minutes_vote || '';
  if (!tally || tally === tallyText(before) || tally === shortTally(before)) patch.minutes_vote = tallyText(after);
  const action = values.minutes_action || '';
  if (fillOutcome && !values.minutes_vote_needed && (!action || action === outcomeText(before))) patch.minutes_action = outcomeText(after);
  return patch;
}

/** Field changes for pressing one member's vote button. Pressing the same vote again removes it. */
export function voteChange(values: Outcome, rows: RollCallVote[], member: string, vote: string, { fillOutcome = false } = {}) {
  return votesChange(values, rows, rows.map((r) => (r.member === member ? { ...r, vote: r.vote === vote ? '' : vote } : r)), fillOutcome);
}

/** "Present: Lee, Patel. Absent: Ruiz." as the names after "Absent". */
const absentText = (attendance: string) => (/absent\s*:([^\n;]*)/i.exec(attendance)?.[1] || '').split(/present\s*:/i)[0].toLowerCase();

/** Field changes for "All Ayes": everyone votes aye but those who are absent, by their vote or by the attendance. */
export function allAyes(values: Outcome, rows: RollCallVote[], attendance = '', { fillOutcome = false } = {}) {
  const away = absentText(attendance);
  return votesChange(values, rows, rows.map((r) => ({ ...r, vote: r.vote === 'absent' || away.includes(nameKey(r.member)) ? 'absent' : 'aye' })), fillOutcome);
}

/** The attendance when nobody is missing, for the clerk to correct. */
export const everyonePresent = (members: string[]) => `Present: ${members.join(', ')}. Absent: none.`;

/** Saved minutes fields of an item, by API field name. */
export function itemMinutes(item: AgendaItem | null | undefined): ItemMinutes {
  return {
    minutes_action: item?.minutes_action || '',
    minutes_motion_by: item?.minutes_motion_by || '',
    minutes_second_by: item?.minutes_second_by || '',
    minutes_vote: item?.minutes_vote || '',
    minutes_notes: item?.minutes_notes || '',
    ordinance_number: item?.ordinance_number || '',
    minutes_roll_call: Array.isArray(item?.minutes_roll_call) ? item.minutes_roll_call : [],
    minutes_vote_needed: item?.minutes_vote_needed || '',
  };
}

export function trimmed(fields: object) {
  return Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, typeof v === 'string' ? v.trim() : v]));
}
