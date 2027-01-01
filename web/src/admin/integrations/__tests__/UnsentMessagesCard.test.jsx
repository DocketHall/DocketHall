import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import UnsentMessagesCard from '../UnsentMessagesCard.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const message = {
  id: 4, kind: 'email', subject: 'Permit update', recipient: 'r@x.org', status: 'failed', attempts: 6,
  last_error: 'Could not send the email (OSError)', created_at: '2026-01-02T03:04:05Z', can_retry: true,
};

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
});

describe('UnsentMessagesCard', () => {
  it('lists a failed message and sends it again', async () => {
    serveApi(mockApi, { '/api/integrations/outbox': { waiting: 1, messages: [message] } });
    render(<UnsentMessagesCard />);
    fireEvent.click(await screen.findByRole('button', { name: 'Retry Permit update to r@x.org' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('The message will be sent again.', 'ok'));
    expect(apiCalls(mockApi, 'POST', '/api/integrations/outbox/4/retry')).toHaveLength(1);
    await waitFor(() => expect(screen.getByRole('heading', { name: /Unsent Messages/ })).toHaveFocus());
  });

  it('offers no retry for a message whose text is gone', async () => {
    serveApi(mockApi, { '/api/integrations/outbox': { messages: [{ ...message, can_retry: false }] } });
    render(<UnsentMessagesCard />);
    expect(await screen.findByText('Could not send the email (OSError)')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Retry/ })).not.toBeInTheDocument();
  });
});
