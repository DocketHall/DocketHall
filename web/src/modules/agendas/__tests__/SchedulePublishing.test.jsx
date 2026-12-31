import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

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

  it('says which time was set when the person began to choose, or when they cancel', async () => {
    const earlier = '2099-01-05T09:30:00+00:00';
    const opened = () => mockApi.mock.calls.map(([, options]) => options.opened);
    mockApi.mockRejectedValue(new Error('Server busy'));
    const { rerender } = show(earlier);
    fireEvent.change(screen.getByLabelText('Publish At (required)'), { target: { value: '2099-02-05T09:30' } });
    rerender(<SchedulePublishing agenda={{ id: 10, scheduled_publish_at: null }} setAgenda={setAgenda} />);
    schedule('2099-03-05T09:30');
    await waitFor(() => expect(opened()).toEqual([{ scheduled_publish_at: earlier }]));
    rerender(<SchedulePublishing agenda={{ id: 10, scheduled_publish_at: earlier }} setAgenda={setAgenda} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel Schedule' }));
    await waitFor(() => expect(opened()).toHaveLength(2));
    expect(opened()[1]).toEqual({ scheduled_publish_at: earlier });
    expect(await screen.findByRole('alert')).toHaveTextContent('Server busy');
  });

  it('refuses a time that has passed, and keeps it to be corrected', async () => {
    show();
    schedule('2001-01-05T09:30');
    expect(await screen.findByRole('alert')).toHaveTextContent('have not passed');
    expect(screen.getByLabelText('Publish At (required)')).toHaveValue('2001-01-05T09:30');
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
