/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { voteChange } from '../rollCall.js';
import BoardActiveItem from '../board/BoardActiveItem.jsx';
import { describeChanges, snapshot } from '../board/boardChanges.js';
import FurtherMotions from '../minutes/FurtherMotions.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const MOTIONS = '/api/agendas/10/items/7/motions';
const motion = (id, text, fields = {}) => ({
  id, position: id, motion: text, minutes_action: '', minutes_motion_by: '', minutes_second_by: '', minutes_vote: '',
  minutes_roll_call: [], minutes_vote_needed: '', ...fields,
});
const sent = (method) => mockApi.mock.calls.filter(([, opts]) => opts?.method === method)
  .map(([path, opts]) => [path, opts.body && JSON.parse(opts.body)]);

describe('further motions on an item', () => {
  let motions;
  function Item() {
    const [item, setItem] = useState({ id: 7, position: 4, title: 'Ordinance', motions });
    return <FurtherMotions agendaId={10} item={item} members={['Lee', 'Ito']} onSaved={(agenda) => setItem(agenda.items[0])} />;
  }
  const answer = (next) => { mockApi.mockResolvedValue({ items: [{ id: 7, position: 4, title: 'Ordinance', motions: next }] }); };
  const fill = (scope, label, value) => fireEvent.change(within(scope).getByLabelText(label), { target: { value } });

  beforeEach(() => {
    mockApi.mockReset();
    motions = [motion(1, 'Adopt it', { minutes_vote: '3-2' }), motion(2, 'Publish a summary')];
  });

  it('adds a motion with the vote it needs, and then shows it', async () => {
    motions = [];
    render(<Item />);
    fireEvent.click(screen.getByRole('button', { name: '+ Another Motion: item 4' }));
    const form = screen.getByRole('group', { name: 'new motion 2 on item 4' });
    expect(within(form).getByLabelText(/^Motion \(required\)|^Motion$/)).toHaveFocus();
    fill(form, /^Motion \(required\)|^Motion$/, ' Publish a summary ');
    fill(form, 'Vote Needed', 'four_fifths_members');
    fireEvent.click(within(form).getByRole('button', { name: 'Lee: vote aye, new motion 2 on item 4' }));
    answer([motion(5, 'Publish a summary')]);
    fireEvent.click(within(form).getByRole('button', { name: /^Save Motion/ }));
    expect(await screen.findByRole('group', { name: 'motion 2 on item 4' })).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: /^new motion/ })).not.toBeInTheDocument();
    expect(sent('POST')).toEqual([[MOTIONS, {
      motion: 'Publish a summary', minutes_motion_by: '', minutes_second_by: '', minutes_action: '', minutes_vote: '1-0',
      minutes_roll_call: [{ member: 'Lee', vote: 'aye' }], minutes_vote_needed: 'four_fifths_members',
    }]]);
  });

  it('saves only what changed, and only on its own motion', async () => {
    render(<Item />);
    const second = screen.getByRole('group', { name: 'motion 3 on item 4' });
    fill(second, 'Action Taken', 'Tabled');
    answer([motions[0], { ...motions[1], minutes_action: 'Tabled' }]);
    fireEvent.click(within(second).getByRole('button', { name: /^Save Motion/ }));
    await waitFor(() => expect(sent('PATCH')).toEqual([[`${MOTIONS}/2`, { minutes_action: 'Tabled' }]]));
    expect(mockApi.mock.calls[0][1].opened).toMatchObject({ minutes_action: '' });
  });

  it('deletes the motion chosen, and says why when it cannot', async () => {
    render(<Item />);
    mockApi.mockRejectedValueOnce(new Error('Only an administrator can modify approved minutes'));
    fireEvent.click(screen.getByRole('button', { name: 'Delete Motion: motion 2 on item 4' }));
    expect(await screen.findByText('Only an administrator can modify approved minutes')).toBeInTheDocument();
    answer([motions[1]]);
    fireEvent.click(screen.getByRole('button', { name: 'Delete Motion: motion 2 on item 4' }));
    await waitFor(() => expect(screen.getAllByRole('group')).toHaveLength(1));
    expect(sent('DELETE').map(([path]) => path)).toEqual([`${MOTIONS}/1`, `${MOTIONS}/1`]);
    expect(screen.getByDisplayValue('Publish a summary')).toBeInTheDocument();
  });
});

describe('a motion that needs more than the usual vote', () => {
  const rows = [{ member: 'Lee', vote: '' }];
  it('leaves the result to the clerk', () => {
    expect(voteChange({}, rows, 'Lee', 'aye', { fillOutcome: true }).minutes_action).toBe('Passed');
    expect(voteChange({ minutes_vote_needed: 'majority_members' }, rows, 'Lee', 'aye', { fillOutcome: true })).not.toHaveProperty('minutes_action');
  });
});

describe('the voting board', () => {
  const active = (motions) => ({ id: 7, position: 4, title: 'Ordinance', section: '', minutes_roll_call: [], motions });
  const summary = motion(2, 'Publish a summary', { minutes_action: 'Passed', minutes_vote: '5-0' });

  it('shows each further motion with its result', () => {
    render(<BoardActiveItem active={active([summary])} />);
    expect(screen.getByRole('heading', { name: 'Further motion: Publish a summary' })).toBeInTheDocument();
    expect(screen.getByText('5-0')).toBeInTheDocument();
  });

  it('announces a further motion once, when its result changes', () => {
    const before = snapshot({ active_item: active([motion(2, 'Publish a summary')]) });
    const after = snapshot({ active_item: active([summary]) });
    expect(describeChanges(before, after)).toBe('Further motion: Publish a summary. Passed. 5-0.');
    expect(describeChanges(after, after)).toBe('');
  });
});
