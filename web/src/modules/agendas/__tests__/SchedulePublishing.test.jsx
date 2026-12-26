import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

import SchedulePublishing from '../detail/SchedulePublishing.jsx';

const sent = () => mockApi.mock.calls.map(([path, opts]) => [path, JSON.parse(opts.body)]);

describe('publishing an agenda later', () => {
  const setAgenda = vi.fn();
  const show = (scheduled = null) => render(
    <SchedulePublishing agenda={{ id: 10, scheduled_publish_at: scheduled }} setAgenda={setAgenda} />,
  );
  const schedule = (when) => {
    fireEvent.change(screen.getByLabelText('Publish At (required)'), { target: { value: when } });
    fireEvent.submit(screen.getByRole('button', { name: 'Schedule Publishing' }).closest('form'));
  };

  beforeEach(() => { mockApi.mockReset(); setAgenda.mockReset(); });

  it('sends the chosen time of this computer and keeps the returned agenda', async () => {
    mockApi.mockResolvedValue({ id: 10 });
    show();
    schedule('2099-01-05T09:30');
    await waitFor(() => expect(setAgenda).toHaveBeenCalledWith({ id: 10 }));
    expect(sent()).toEqual([['/api/agendas/10', { scheduled_publish_at: new Date('2099-01-05T09:30').toISOString() }]]);
  });

  it('refuses a time that has passed', () => {
    show();
    schedule('2001-01-05T09:30');
    expect(screen.getByRole('alert')).toHaveTextContent('have not passed');
    expect(mockApi).not.toHaveBeenCalled();
  });

  it('says when it will publish, and cancels', async () => {
    mockApi.mockResolvedValue({ id: 10 });
    show('2099-01-05T09:30:00+00:00');
    expect(screen.getByText(/will be published on .*2099/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel Schedule' }));
    await waitFor(() => expect(sent()).toEqual([['/api/agendas/10', { scheduled_publish_at: '' }]]));
  });

  it('shows why the server refuses', async () => {
    mockApi.mockRejectedValue(new Error('Set the meeting date before publishing this agenda.'));
    show();
    schedule('2099-01-05T09:30');
    expect(await screen.findByRole('alert')).toHaveTextContent('Set the meeting date');
    expect(setAgenda).not.toHaveBeenCalled();
  });
});
