import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, stubFetch } from '../../test/fetch.js';
import RequestAccessibleVersionButton from '../RequestAccessibleVersionButton.jsx';

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  document.title = '';
});

describe('RequestAccessibleVersionButton', () => {
  it('works signed out, names the document, shows the city phone and keeps focus', async () => {
    const fetchMock = stubFetch({
      '/api/pdf/public/accessibility-contact': { contact_phone: '555-0100', contact_name: 'Sam Lee' },
      '/api/pdf/public/remediation-requests': { message: 'Accessibility request #4 received.' },
    });
    render(<RequestAccessibleVersionButton documentTitle="Budget.pdf" sourceType="record" sourceId={7} />);
    fireEvent.click(screen.getByRole('button', { name: 'Request an accessible version of Budget.pdf' }));
    expect(await screen.findByRole('link', { name: '555-0100' })).toHaveAttribute('href', 'tel:5550100');
    fireEvent.change(screen.getByLabelText('Phone (optional)'), { target: { value: '555-0123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    const done = await screen.findByText('Accessibility request #4 received.', { selector: 'p' });
    await waitFor(() => expect(done).toHaveFocus());
    const sent = JSON.parse(fetchMock.mock.calls.find(([u]) => String(u).includes('remediation'))[1].body);
    expect(sent).toMatchObject({ source_type: 'record', source_id: 7, requester_phone: '555-0123' });
  });
});

describe('accessible version requests without email', () => {
  const open = () => {
    render(<RequestAccessibleVersionButton documentTitle="Budget.pdf" />);
    fireEvent.click(screen.getByRole('button', { name: /Request an accessible version/ }));
  };

  it('keeps a server error on screen', async () => {
    stubFetch({
      '/api/pdf/public/remediation-requests': () => reply({ detail: 'Enter a valid email address.' }, 400),
    });
    open();
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a valid email address.');
    expect(screen.getByLabelText('Phone (optional)')).toBeInTheDocument();
  });
});
