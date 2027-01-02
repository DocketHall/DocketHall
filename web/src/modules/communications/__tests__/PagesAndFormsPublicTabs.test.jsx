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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reply, stubFetch } from '../../../test/fetch.js';
import { forgetKnownContact } from '../../../core/contactPrefill.js';
import { FormsPublicTab, PagesPublicTab } from '../PagesAndFormsPublicTabs.jsx';
import { CONTACT_NEEDED } from '../../../core/contactLimits.js';

describe('FormsPublicTab', () => {
  let routes;
  const facility = { id: 1, name: 'Hall', daily_fee: '$50.00', hourly_fee: '' };
  const requests = (path) => fetch.mock.calls.filter(([url]) => url.split('?')[0] === path);

  beforeEach(() => {
    forgetKnownContact();
    history.replaceState(null, '', '/');
    routes = {
      '/api/payments/config': reply({ enabled: true }),
      '/api/calendar/public': reply({ facilities: [facility], items: [], booked_slots: [] }),
      '/api/calendar/programs/public': reply([]),
    };
    vi.stubGlobal('fetch', vi.fn(async (url) => routes[url.split('?')[0]] || reply({ detail: 'Not found' }, 404)));
  });

  afterEach(() => vi.unstubAllGlobals());

  const poll = { id: 1, title: 'Park poll', form_kind: 'poll', allow_anonymous: true, show_poll_results: true, fields: [], poll_results: { total_votes: 1, tallies: { q1: { Yes: 1 } }, labels: { q1: 'Build a new park?' } } };
  const form = { id: 2, title: 'Records', form_kind: 'form', allow_anonymous: true, fields: [], description: '' };

  it.each(['999', 'none'])('says that the form in the address was not found (%s)', async (id) => {
    routes['/api/forms/public'] = reply([poll]);
    const { rerender } = render(<FormsPublicTab initialItemId={id} />);
    expect(await screen.findByText('That form was not found.')).toBeInTheDocument();
    rerender(<FormsPublicTab initialItemId="1" />);
    expect(screen.queryByText('That form was not found.')).toBeNull();
  });

  it('opens a form by its name in the address', async () => {
    routes['/api/forms/public'] = reply([{ ...form, slug: 'records' }]);
    render(<FormsPublicTab initialItemId="records" />);
    expect(await screen.findByRole('button', { name: 'Close' })).toBeInTheDocument();
    expect(screen.queryByText('That form was not found.')).toBeNull();
  });

  it('says that the poll in the address has closed', async () => {
    routes['/api/forms/public'] = reply([poll]);
    routes['/api/forms/public/7/closed'] = reply({ title: 'Bridge name poll', closed_on: '2026-03-02' });
    render(<FormsPublicTab initialItemId="7" />);
    expect((await screen.findByText('Bridge name poll is closed.')).closest('p')).toHaveTextContent('It took answers until 2 Mar 2026.');
    expect(screen.queryByText('That form was not found.')).toBeNull();
  });

  it('names the question above each poll result', async () => {
    routes['/api/forms/public'] = reply([poll]);
    render(<FormsPublicTab initialItemId="1" />);
    expect(await screen.findByRole('heading', { name: 'Build a new park?' })).toBeInTheDocument();
  });

  it('asks for an email or a phone number on a form that is not anonymous', async () => {
    routes['/api/forms/public'] = reply([{ ...form, allow_anonymous: false }]);
    routes['/api/forms/public/2/submit'] = reply({ id: 9 }, 201);
    render(<FormsPublicTab initialItemId="2" />);
    fireEvent.change(await screen.findByLabelText(/^Your Name/), { target: { value: 'Pat' } });
    expect(screen.getByText(new RegExp(CONTACT_NEEDED))).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Phone'), { target: { value: '651-555-0142' } });
    expect(screen.queryByText(new RegExp(CONTACT_NEEDED))).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Submit Form' }));
    await screen.findByText(/Your form has been submitted/);
    const sent = JSON.parse(fetch.mock.calls.find(([url]) => url.endsWith('/submit'))[1].body);
    expect(sent).toMatchObject({ submitter_name: 'Pat', submitter_email: '', submitter_phone: '651-555-0142' });
  });

  it('labels informal polls and asks for sign-in on the others', async () => {
    routes['/api/forms/public'] = reply([poll, { ...poll, id: 3, title: 'Budget poll', allow_anonymous: false }]);
    const { unmount } = render(<FormsPublicTab initialItemId="1" />);
    expect(await screen.findByText(/This is an informal poll/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Submit Vote' })).toBeEnabled();
    unmount();
    const second = render(<FormsPublicTab initialItemId="3" />);
    expect(await screen.findByText(/Each person can vote once\. Sign in/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Submit Vote' })).toBeDisabled();
    second.unmount();
    render(<FormsPublicTab me={{ username: 'resident' }} initialItemId="3" />);
    expect(await screen.findByRole('button', { name: 'Submit Vote' })).toBeEnabled();
  });

  it('gives a voter the confirmation number too', async () => {
    routes['/api/forms/public'] = reply([poll]);
    routes['/api/forms/public/1/submit'] = reply({ id: 8 });
    render(<FormsPublicTab initialItemId="1" />);
    fireEvent.submit((await screen.findByRole('button', { name: 'Submit Vote' })).closest('form'));
    expect(await screen.findByRole('heading', { name: 'Thank you! Your vote has been recorded. Your confirmation number is #8' })).toBeInTheDocument();
  });

  it('submits once and then puts the form away', async () => {
    routes['/api/forms/public'] = reply([form]);
    routes['/api/forms/public/2/submit'] = reply({ id: 57 });
    render(<FormsPublicTab initialItemId="2" />);
    const el = (await screen.findByRole('button', { name: 'Submit Form' })).closest('form');
    fireEvent.submit(el);
    fireEvent.submit(el);
    expect(await screen.findByRole('heading', { name: 'Thank you! Your form has been submitted. Your confirmation number is #57' })).toBeInTheDocument();
    expect(requests('/api/forms/public/2/submit')).toHaveLength(1);
    expect(screen.queryByRole('button', { name: 'Submit Form' })).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Submit Another Response' }));
    expect(screen.getByRole('button', { name: 'Submit Form' })).toBeInTheDocument();
  });

  it('keeps the answers when the open form is opened again', async () => {
    const fields = [{ key: 'why', label: 'Why', type: 'text' }];
    routes['/api/forms/public'] = reply([{ ...form, fields }]);
    render(<FormsPublicTab />);
    const open = await screen.findByRole('button', { name: 'Open Form: Records' });
    fireEvent.click(open);
    fireEvent.change(await screen.findByLabelText('Why'), { target: { value: 'A long story' } });
    fireEvent.click(open);
    expect(screen.getByLabelText('Why')).toHaveValue('A long story');
    expect(document.activeElement).toHaveTextContent('Records');
  });

  it('keeps a refused form as it was typed, and the name for the next one', async () => {
    const fields = [{ key: 'why', label: 'Why', type: 'text' }];
    routes['/api/forms/public'] = reply([{ ...form, fields }, { ...form, id: 4, title: 'Parade', fields }]);
    routes['/api/forms/public/2/submit'] = reply({ detail: 'Too many forms' }, 429);
    const { rerender } = render(<FormsPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Open Form: Records' }));
    fireEvent.change(await screen.findByLabelText(/^Your Name/), { target: { value: 'Pat' } });
    fireEvent.change(screen.getByLabelText('Why'), { target: { value: 'A long story' } });
    rerender(<FormsPublicTab me={{ email: 'pat@example.com', first_name: 'Patricia' }} />);
    expect(screen.getByLabelText(/^Your Name/)).toHaveValue('Pat');
    expect(screen.getByLabelText(/^Email/)).toHaveValue('pat@example.com');
    fireEvent.click(screen.getByRole('button', { name: 'Submit Form' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many forms');
    expect(screen.getByLabelText('Why')).toHaveValue('A long story');

    routes['/api/forms/public/2/submit'] = reply({ id: 57 });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Form' }));
    await screen.findByText(/Your form has been submitted/);
    expect(JSON.parse(requests('/api/forms/public/2/submit')[1][1].body)).toEqual({
      submitter_name: 'Pat', submitter_email: 'pat@example.com', submitter_phone: '', responses: { why: 'A long story' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Open Form: Parade' }));
    expect(await screen.findByLabelText('Why')).toHaveValue('');
    expect(screen.queryByText(/has been submitted/)).toBeNull();
  });

  it('starts questions about the sender with their account details, and sends what they change', async () => {
    const fields = [{ key: 'who', label: 'Full name', type: 'name' }, { key: 'mail', label: 'Best email', type: 'email' }];
    routes['/api/forms/public'] = reply([{ ...form, fields }]);
    routes['/api/forms/public/2/submit'] = reply({ id: 57 });
    render(<FormsPublicTab me={{ email: 'pat@example.com', first_name: 'Pat', last_name: 'Doe' }} initialItemId="2" />);
    await waitFor(() => expect(screen.getByLabelText('Full name')).toHaveValue('Pat Doe'));
    fireEvent.change(screen.getByLabelText('Best email'), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Form' }));
    await screen.findByRole('heading', { name: 'Thank you! Your form has been submitted. Your confirmation number is #57' });
    expect(JSON.parse(requests('/api/forms/public/2/submit')[0][1].body).responses).toEqual({ who: 'Pat Doe', mail: '' });
  });

  it('does not call a failed load an empty list', async () => {
    routes['/api/forms/public'] = reply({ detail: 'Busy' }, 503);
    routes['/api/pages/public'] = reply({ detail: 'Busy' }, 503);
    render(<><FormsPublicTab /><PagesPublicTab /></>);
    await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(2));
    expect(screen.queryByText('No active forms or polls right now.')).toBeNull();
    expect(screen.queryByText(/No city information pages/)).toBeNull();
  });
});

describe('rejected answers', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
    document.title = '';
  });

  const form = {
    id: 1,
    title: 'House watch',
    form_kind: 'form',
    allow_anonymous: true,
    fields: [
      { key: 'away', label: 'Dates away', type: 'text', required: true },
      { key: 'pets', label: 'Pets at home', type: 'radio', options: ['Dog', 'None'], required: true, help_text: 'Pick one.' },
    ],
  };

  it('marks and focuses only the field the server rejected', async () => {
    stubFetch({
      '/api/forms/public': [form],
      '/api/forms/public/1/submit': () => ({
        ok: false,
        status: 400,
        json: async () => ({ detail: [{ loc: ['body', 'responses', 'away'], msg: "'Dates away' is required" }] }),
      }),
    });
    render(<FormsPublicTab initialItemId="1" />);
    const away = await screen.findByLabelText(/^Dates away/);
    fireEvent.submit(away.closest('form'));
    await waitFor(() => expect(away).toHaveAttribute('aria-invalid', 'true'));
    await waitFor(() => expect(away).toHaveFocus());
    expect(screen.getByLabelText(/^Your Name/)).not.toHaveAttribute('aria-invalid');
    expect(screen.getByLabelText(/^Email/)).not.toHaveAttribute('aria-invalid');
    expect(document.title).toContain('House watch');
  });
});

describe('asking for an accessible version from the accessibility statement', () => {
  const ask = async (search) => {
    history.replaceState(null, '', `/pages/accessibility-statement${search}`);
    const fetchMock = stubFetch({
      '/api/pages/public': { pages: [], quick_links: [] },
      '/api/pdf/public/remediation-requests': { message: 'Accessibility request #4 received.' },
    });
    const { container } = render(<PagesPublicTab me={{ email: 'pat@example.org' }} initialItemId="accessibility-statement" />);
    fireEvent.click(await screen.findByRole('button', { name: /Request an accessible version/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    await screen.findByText('Accessibility request #4 received.', { selector: 'h3' });
    expect(container.querySelector('b[data-planted]')).toBeNull();
    return JSON.parse(fetchMock.mock.calls.find(([u]) => String(u).includes('remediation'))[1].body);
  };

  afterEach(() => {
    vi.unstubAllGlobals();
    history.replaceState(null, '', '/');
  });

  it('is about the document the reader came from', async () => {
    const title = 'Budget <b data-planted>2026</b>';
    const query = new URLSearchParams({ document: title, document_url: '/api/records/public/files/7/download', source_type: 'record', source_id: '7' });
    expect(await ask(`?${query}`)).toMatchObject({
      document_title: title, document_url: '/api/records/public/files/7/download', source_type: 'record', source_id: 7,
    });
  });

  it('is about any city document when the link leads to another site', async () => {
    expect(await ask('?document=Budget&document_url=https%3A%2F%2Fevil.example%2F')).toMatchObject({
      document_title: 'a city document', document_url: '/pages/accessibility-statement', source_id: null,
    });
  });
});
