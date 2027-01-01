import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, stubFetch } from '../../test/fetch.js';
import { forgetKnownContact } from '../contactPrefill.js';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import RequestAccessibleVersionButton from '../RequestAccessibleVersionButton.jsx';
import { refuseWithoutContact } from '../../test/contact.js';
import { CONTACT_NEEDED } from '../contactLimits.js';

afterEach(() => {
  vi.unstubAllGlobals();
  forgetKnownContact();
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
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '555-0123' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    const done = await screen.findByText('Accessibility request #4 received.', { selector: 'h3' });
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
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'pat@example.org' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a valid email address.');
    expect(screen.getByLabelText('Phone')).toBeInTheDocument();
  });
});

it('keeps nothing that was typed once the dialog is closed', async () => {
  stubFetch({});
  render(<><ConfirmDialogHost /><RequestAccessibleVersionButton documentTitle="Budget.pdf" /></>);
  const open = async () => fireEvent.click(await screen.findByRole('button', { name: /Request an accessible version/ }));
  await open();
  const phone = screen.getByLabelText('Phone');
  phone.focus();
  fireEvent.change(phone, { target: { value: '555-0100' } });
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  await open();
  expect(screen.getByLabelText('Phone')).toHaveValue('');
});

describe('what a request must say', () => {
  const PACKET = { label: 'Full packet', title: 'May meeting: Full packet', url: '/packet.pdf', sourceType: 'agenda_packet', sourceId: 3 };
  const MINUTES = { label: 'Minutes', title: 'May meeting: Minutes', url: '/minutes.pdf', sourceType: 'agenda_minutes', sourceId: 3 };
  const ME = { email: 'pat@example.org', first_name: 'Pat', last_name: 'Doe' };
  const DONE = 'Accessibility request #4 received.';
  const submit = () => fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
  const show = (props) => {
    const fetchMock = stubFetch({ '/api/pdf/public/remediation-requests': { message: DONE } });
    render(<RequestAccessibleVersionButton documentTitle="May meeting" {...props} />);
    fireEvent.click(screen.getByRole('button', { name: /Request an accessible version/ }));
    return () => fetchMock.mock.calls.filter(([u]) => String(u).includes('remediation')).map(([, init]) => JSON.parse(init.body));
  };

  it('marks both fields when the city has no way to reply, and does not need a name', async () => {
    const sent = show({});
    refuseWithoutContact('requester_email', 'requester_phone');
    submit();
    expect(await screen.findByRole('alert')).toHaveTextContent(CONTACT_NEEDED);
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveFocus());
    expect(screen.getByLabelText('Phone')).toHaveAttribute('aria-invalid', 'true');
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '555-0100' } });
    submit();
    await screen.findByText(DONE, { selector: 'h3' });
    expect(sent()[0]).toMatchObject({ requester_name: '', requester_phone: '555-0100' });
  });

  it('says on the email and phone fields that one of them is needed', () => {
    show({});
    for (const name of ['Email', 'Phone']) {
      expect(screen.getByLabelText(name)).toHaveAccessibleDescription(new RegExp(CONTACT_NEEDED));
    }
  });

  it('starts with the details of the person who is signed in', () => {
    show({ me: ME });
    expect(screen.getByLabelText('Your name (optional)')).toHaveValue('Pat Doe');
    expect(screen.getByLabelText('Email')).toHaveValue('pat@example.org');
  });

  it('asks which document is meant and sends that one', async () => {
    const sent = show({ me: ME, documents: [PACKET, MINUTES] });
    const which = screen.getByRole('combobox', { name: /Which document/ });
    expect(which).toBeRequired();
    fireEvent.change(which, { target: { value: '1' } });
    submit();
    await screen.findByText(DONE, { selector: 'h3' });
    expect(sent()[0]).toMatchObject({ source_type: 'agenda_minutes', source_id: 3, document_title: 'May meeting: Minutes', document_url: '/minutes.pdf' });
  });

  it('keeps the request number on the page after the dialog is closed', async () => {
    show({ me: ME });
    submit();
    fireEvent.click(await screen.findByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(screen.getByText(DONE, { selector: '.field-hint' })).toBeInTheDocument();
  });
});
