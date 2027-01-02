/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { describe, expect, it } from 'vitest';
import { itemMinutes, rollCallRows, trimmed, voteChange } from '../rollCall.js';

const rows = (ann = '', bo = '') => [{ member: 'Ann', vote: ann }, { member: 'Bo', vote: bo }];

describe('roll call', () => {
  it('lists the roster and anyone else with a recorded vote, once each', () => {
    const votes = [{ member: 'ann', vote: 'aye' }, { member: 'Cy', vote: 'nay' }];
    expect(rollCallRows(votes, ['Ann', 'Bo', '  '])).toEqual([
      { member: 'ann', vote: 'aye' },
      { member: 'Bo', vote: '' },
      { member: 'Cy', vote: 'nay' },
    ]);
    expect(rollCallRows(null, null)).toEqual([]);
  });

  it('records a vote and fills in the tally, and the outcome when asked', () => {
    expect(voteChange({}, rows(), 'Ann', 'aye')).toEqual({
      minutes_roll_call: [{ member: 'Ann', vote: 'aye' }],
      minutes_vote: '1-0',
    });
    expect(voteChange({}, rows(), 'Ann', 'aye', { fillOutcome: true }).minutes_action).toBe('Passed');
  });

  it('removes a vote pressed a second time, with what it had filled in', () => {
    const values = { minutes_vote: '1-0', minutes_action: 'Passed' };
    expect(voteChange(values, rows('aye'), 'Ann', 'aye', { fillOutcome: true })).toEqual({
      minutes_roll_call: [],
      minutes_vote: '',
      minutes_action: '',
    });
  });

  it('leaves a tally and outcome the clerk typed', () => {
    const values = { minutes_vote: 'Voice vote', minutes_action: 'Tabled' };
    const patch = voteChange(values, rows(), 'Ann', 'aye', { fillOutcome: true });
    expect(Object.keys(patch)).toEqual(['minutes_roll_call']);
  });

  it('counts abstentions and fails a tie', () => {
    expect(voteChange({ minutes_vote: '1-0' }, rows('aye'), 'Bo', 'abstain').minutes_vote).toBe('1-0 · 1 Abstain');
    expect(voteChange({}, rows('aye'), 'Bo', 'nay', { fillOutcome: true }).minutes_action).toBe('Failed');
  });

  it('reads saved minutes with blanks for what is missing, and trims text', () => {
    expect(itemMinutes(null)).toEqual({
      minutes_action: '',
      minutes_motion_by: '',
      minutes_second_by: '',
      minutes_vote: '',
      minutes_vote_needed: '',
      minutes_notes: '',
      ordinance_number: '',
      minutes_roll_call: [],
    });
    expect(trimmed({ a: ' x ', b: [' y '] })).toEqual({ a: 'x', b: [' y '] });
  });
});
