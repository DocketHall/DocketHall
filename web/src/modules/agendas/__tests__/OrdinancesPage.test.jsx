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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import { sentBodies, serveApi } from '../../../test/api.js';
import OrdinancesPage from '../OrdinancesPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const URL = '/api/agendas/ordinances';
const step = (label, fields = {}) => ({ label, done_on: '', due_on: '', late: false, ...fields });
const ordinance = (id, fields = {}) => ({
  id, number: `2026-0${id}`, title: 'Bare ground', code_section: '', summary: '', first_reading_on: '', hearing_on: '', hearing_notice_on: '',
  hearing_proof_on: '', adopted_on: '', publish_as: 'full', summary_approved_on: '', published_on: '', publication_proof_on: '', code_updated_on: '', effective_on: '',
  outcome: '', notes: '', steps: [step('Adopt the ordinance')], problems: [], meetings: [], ...fields,
});

describe('the ordinances page', () => {
  let routes;
  let onNavigate;
  const open = async () => {
    render(<ToastProvider><OrdinancesPage onNavigate={onNavigate} /></ToastProvider>);
    await screen.findByRole('article', { name: /2026-01/ });
  };
  const choose = (number, action) => {
    fireEvent.click(screen.getByRole('button', { name: `More actions for ordinance ${number}` }));
    fireEvent.click(screen.getByRole('menuitem', { name: `${action} for ordinance ${number}` }));
  };
  const card = (number) => screen.getByRole('article', { name: new RegExp(number) });

  beforeEach(() => {
    mockApi.mockReset();
    onNavigate = vi.fn();
    routes = {
      [`${URL}?show=under_way&limit=500&offset=0`]: [
        ordinance(1, {
          hearing_on: '2026-06-20', problems: ['No hearing notice is recorded.'],
          steps: [step('Publish the hearing notice', { due_on: '2026-06-10', late: true }), step('Adopt the ordinance', { done_on: '2026-06-20' })],
          meetings: [{ agenda_id: 9, item_id: 4, agenda_title: 'June Meeting', body: 'City Council', meeting_date: '2026-06-20', minutes_action: 'Passed', minutes_vote: '4-1' }],
        }),
        ordinance(2, { adopted_on: '2026-06-20' }),
      ],
      [`${URL}?show=all&limit=500&offset=0`]: [ordinance(1), ordinance(2), ordinance(3, { outcome: 'withdrawn' })],
      [`POST ${URL}`]: ordinance(4),
      [`PATCH ${URL}/2`]: ordinance(2),
      [`${URL}/1/notice?kind=hearing`]: { text: 'NOTICE OF PUBLIC HEARING' },
      [`${URL}/2/notice?kind=adoption`]: new Error('Enter the summary first.'),
    };
    serveApi(mockApi, routes);
  });

  it('shows what is late, what is done, what does not fit, and the meetings', async () => {
    await open();
    const first = within(card('2026-01'));
    expect(first.getByText('Was due 10 Jun 2026')).toBeInTheDocument();
    expect(first.getByText('Done 20 Jun 2026')).toBeInTheDocument();
    expect(first.getByText('No hearing notice is recorded.')).toBeInTheDocument();
    fireEvent.click(first.getByRole('button', { name: 'June Meeting' }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/9');
    expect(within(card('2026-02')).getByText('To do')).toBeInTheDocument();
  });

  it('shows finished ones only when all are asked for', async () => {
    await open();
    expect(screen.queryByRole('article', { name: /2026-03/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'All' }));
    expect(await screen.findByText('Withdrawn')).toBeInTheDocument();
  });

  it('adds one', async () => {
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Add Ordinance' }));
    const form = within(screen.getByRole('dialog'));
    fireEvent.change(form.getByLabelText(/^Ordinance Number/), { target: { value: '2026-04' } });
    fireEvent.change(form.getByLabelText(/^Title/), { target: { value: 'Dogs' } });
    fireEvent.click(form.getByRole('button', { name: 'Save Ordinance' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(sentBodies(mockApi, 'POST', URL)).toEqual([expect.objectContaining({ number: '2026-04', title: 'Dogs', publish_as: 'full' })]);
  });

  it('fills in the next number on request', async () => {
    await open();
    routes['/api/agendas/next-number?kind=ordinance'] = { number: '2026-05' };
    fireEvent.click(screen.getByRole('button', { name: 'Add Ordinance' }));
    fireEvent.click(screen.getByRole('button', { name: 'Use Next Number' }));
    await waitFor(() => expect(screen.getByLabelText(/^Ordinance Number/)).toHaveValue('2026-05'));
  });

  it('sends only what changed on the one that is edited', async () => {
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Edit ordinance 2026-02' }));
    const form = within(screen.getByRole('dialog', { name: 'Edit Ordinance 2026-02' }));
    fireEvent.change(form.getByLabelText('Published'), { target: { value: '2026-07-01' } });
    fireEvent.click(form.getByRole('button', { name: 'Save Ordinance' }));
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${URL}/2`)).toEqual([{ published_on: '2026-07-01' }]));
  });

  it('shows the text of a notice, or says what it still needs', async () => {
    await open();
    choose('2026-01', 'Hearing Notice');
    expect(await screen.findByLabelText('Text of the Notice')).toHaveValue('NOTICE OF PUBLIC HEARING');
    fireEvent.click(within(screen.getByRole('dialog')).getAllByRole('button', { name: /Close|Cancel/ })[0]);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    choose('2026-02', 'Publication Notice');
    expect(await screen.findByText('Enter the summary first.')).toBeInTheDocument();
  });
});
