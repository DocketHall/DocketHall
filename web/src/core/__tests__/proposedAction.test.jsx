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
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { ProposedAction } from '../AiAssistantBar.jsx';
import { PrintMailCard } from '../IntegrationsCards.jsx';
import IntegrationsPage from '../IntegrationsPage.jsx';

const mockApi = vi.hoisted(() => vi.fn());
vi.mock('../api.js', async (importOriginal) => ({ ...(await importOriginal()), api: mockApi }));

afterEach(() => mockApi.mockReset());

describe('ProposedAction', () => {
  it('shows who will see the change and every value in full', () => {
    const body = `${'Long text. '.repeat(100)}Last words.`;
    render(<ProposedAction action={{
      title: 'Create page "Parks"',
      summary: 'Create page',
      visibility: 'Not public: only staff can see this until it is published.',
      details: [{ label: 'Title', value: 'Parks' }, { label: 'Body', value: body }],
    }} />);
    expect(screen.getByText('Create page "Parks"')).toBeInTheDocument();
    expect(screen.getByText(/^Not public/)).toBeInTheDocument();
    expect(screen.getByText('Show all details').closest('details')).toHaveTextContent('Last words.');
  });

  it('falls back to the summary', () => {
    render(<ProposedAction action={{ title: 'Update page', summary: 'Update page: title = Parks' }} />);
    expect(screen.getByText('Update page: title = Parks')).toBeInTheDocument();
  });
});

describe('Saved secrets', () => {
  it('asks for the API key again when the print vendor address changes', async () => {
    mockApi.mockResolvedValue({ enabled: true, vendor: 'lob', api_url: 'https://api.lob.com/v1/letters', has_api_key: true, api_key_masked: '••••1234' });
    render(<PrintMailCard showToast={() => {}} />);
    const key = await screen.findByLabelText(/^API Key \(saved/);
    const url = screen.getByLabelText('API Endpoint URL');
    fireEvent.change(url, { target: { value: 'https://api.lob.com/v2/letters' } });
    expect(key).not.toBeRequired();
    fireEvent.change(url, { target: { value: 'https://mail.example.com/letters' } });
    expect(key).toBeRequired();
    expect(key).toHaveAccessibleDescription(/Enter the API key again/);
  });

  it('asks for the SMTP password again when the server changes', async () => {
    mockApi.mockImplementation(async (path) => (path === '/api/integrations/email'
      ? { smtp_host: 'smtp.example.com', smtp_port: 587, smtp_username: '', sender_email: 'a@example.com', has_password: true, password_masked: '••••', enabled: true }
      : {}));
    render(<IntegrationsPage user={{ role: 'admin', is_infra_admin: true }} initialTab="email" />);
    const host = await screen.findByDisplayValue('smtp.example.com');
    const password = screen.getByLabelText(/^Replace SMTP Password/);
    expect(password).not.toBeRequired();
    fireEvent.change(host, { target: { value: 'smtp.example.net' } });
    expect(password).toBeRequired();
    expect(password).toHaveAccessibleDescription(/Enter the SMTP password again/);
  });
});
