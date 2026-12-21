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

const nameKey = (name) => String(name || '').trim().toLowerCase();

/** One row per member: the roster plus anyone with a recorded vote. */
export function rollCallRows(votes, members) {
  const rows = new Map();
  for (const m of members || []) {
    if (nameKey(m)) rows.set(nameKey(m), { member: m, vote: '' });
  }
  for (const v of Array.isArray(votes) ? votes : []) {
    if (nameKey(v?.member)) rows.set(nameKey(v.member), { member: v.member, vote: v.vote || '' });
  }
  return [...rows.values()];
}

function counts(votes) {
  const n = { aye: 0, nay: 0, abstain: 0, absent: 0 };
  for (const r of votes || []) if (r.vote in n) n[r.vote] += 1;
  return n;
}

export function tallyText(votes) {
  const n = counts(votes);
  if (n.aye + n.nay + n.abstain === 0) return '';
  return [
    `${n.aye}-${n.nay}`,
    n.abstain > 0 && `${n.abstain} Abstain`,
    n.absent > 0 && `${n.absent} Absent`,
  ].filter(Boolean).join(' · ');
}

function shortTally(votes) {
  const n = counts(votes);
  return n.abstain > 0 ? `${n.aye}-${n.nay}-${n.abstain}` : `${n.aye}-${n.nay}`;
}

function outcomeText(votes) {
  const n = counts(votes);
  if (n.aye + n.nay === 0) return '';
  return n.aye > n.nay ? 'Passed' : 'Failed';
}

/**
 * Field changes for pressing one member's vote button (pressing the same vote again removes it).
 * The tally, and the outcome if `fillOutcome`, follow the votes until the clerk types something else.
 */
export function voteChange(values, rows, member, vote, { fillOutcome = false } = {}) {
  const before = rows.filter((r) => r.vote);
  const after = rows
    .map((r) => (r.member === member ? { ...r, vote: r.vote === vote ? '' : vote } : r))
    .filter((r) => r.vote);
  const patch = { minutes_roll_call: after };
  const tally = values.minutes_vote || '';
  if (!tally || tally === tallyText(before) || tally === shortTally(before)) patch.minutes_vote = tallyText(after);
  const action = values.minutes_action || '';
  if (fillOutcome && (!action || action === outcomeText(before))) patch.minutes_action = outcomeText(after);
  return patch;
}

/** Saved minutes fields of an item, by API field name. */
export function itemMinutes(item) {
  return {
    minutes_action: item?.minutes_action || '',
    minutes_motion_by: item?.minutes_motion_by || '',
    minutes_second_by: item?.minutes_second_by || '',
    minutes_vote: item?.minutes_vote || '',
    minutes_notes: item?.minutes_notes || '',
    ordinance_number: item?.ordinance_number || '',
    minutes_roll_call: Array.isArray(item?.minutes_roll_call) ? item.minutes_roll_call : [],
  };
}

export function trimmed(fields) {
  return Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, typeof v === 'string' ? v.trim() : v]));
}
