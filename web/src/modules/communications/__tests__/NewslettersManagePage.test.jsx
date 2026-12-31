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
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import NewslettersManagePage from '../newsletters/NewslettersManagePage.jsx';
import { itHasAnAddress } from '../../../test/editAddress.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

const URL = '/api/communications/newsletters';
const NOTICES = { id: 'notices', label: 'News, Notices & Bids', kind: 'list', count: 4 };
const EVERYONE = { id: 'all', label: 'All Active Subscribers', kind: 'list', count: 9 };
const DRAFT = {
  id: 5, slug: 'week-1', topic: 'notices', subject: 'This week', subtitle: '', window_start: '2026-01-01', window_end: '2026-01-07',
  sections: [], status: 'draft', archive_public: true, sent_at: null, recipient_count: 0,
};
const clerk = { permissions: ['newsletters.manage', 'notices.manage'] };
const admin = { permissions: ['*'] };

function show(me, lists, tab) {
  serveApi(mockApi, {
    [`GET ${URL}/audiences`]: { lists, groups: [] },
    [`GET ${URL}/digests`]: { digests: [DRAFT] },
    [`POST ${URL}/send`]: { queued: true, recipient_count: 4 },
    [`PUT ${URL}/digests/5`]: DRAFT,
  });
  render(<NewslettersManagePage me={me} />, { at: tab && `/app/newsletters-manage/${tab}` });
}

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app/newsletters-manage');
});

describe('who a newsletter goes to', () => {
  it('is only what staff chose, not a list they cannot see', async () => {
    show(clerk, [NOTICES]);
    fireEvent.click(await screen.findByRole('checkbox', { name: /News, Notices & Bids/ }));
    fireEvent.change(screen.getByLabelText(/^Subject/), { target: { value: 'Hello' } });
    fireEvent.change(screen.getByLabelText(/^Message/), { target: { value: 'News' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send Email' }));
    await waitFor(() => expect(sentBodies(mockApi, 'POST', `${URL}/send`)).toHaveLength(1));
    expect(sentBodies(mockApi, 'POST', `${URL}/send`)[0].audiences).toEqual(['notices']);
  });

  it('keeps the message when it is refused, and only the lists once it is sent', async () => {
    show(clerk, [NOTICES]);
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => { if (path === `${URL}/send`) throw new Error('Email is not set up'); return answer(path, opts); });
    fireEvent.click(await screen.findByRole('checkbox', { name: /News, Notices & Bids/ }));
    fireEvent.change(screen.getByLabelText(/^Subject/), { target: { value: 'Hello' } });
    fireEvent.change(screen.getByLabelText(/^Message/), { target: { value: 'News' } });
    fireEvent.click(screen.getByRole('button', { name: 'Send Email' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Email is not set up');
    expect(screen.getByLabelText(/^Message/)).toHaveValue('News');

    mockApi.mockImplementation(answer);
    fireEvent.click(screen.getByRole('button', { name: 'Send Email' }));
    expect(await screen.findByText('Email queued for 4 recipients.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /News, Notices & Bids/ })).toBeChecked());
    expect(screen.getByLabelText(/^Message/)).toHaveValue('');
  });

  it('is nobody until an administrator chooses', async () => {
    show(admin, [EVERYONE, NOTICES]);
    expect(await screen.findByRole('checkbox', { name: /All Active Subscribers/ })).not.toBeChecked();
  });

  it('never becomes everyone when a draft is saved with no list', async () => {
    show(clerk, [NOTICES]);
    fireEvent.click(await screen.findByRole('tab', { name: /Weekly Digests/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Draft' }));
    for (const box of screen.getAllByRole('checkbox', { name: /News, Notices & Bids/ })) if (box.checked) fireEvent.click(box);
    fireEvent.click(screen.getByRole('button', { name: 'Save Draft' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select at least one mailing list');
    expect(apiCalls(mockApi, 'PUT', `${URL}/digests/5`)).toHaveLength(0);
  });
});

describe('importing subscribers', () => {
  it.each([['an administrator', admin, true], ['other staff', clerk, false]])('is offered to %s: %s', async (_who, me, offered) => {
    show(me, [NOTICES]);
    await screen.findByRole('checkbox', { name: /News, Notices & Bids/ });
    expect(Boolean(screen.queryByRole('tab', { name: 'Import CSV' }))).toBe(offered);
  });

  const RESULT = { topic: 'notices', valid: 5, new: 3, already_subscribed: 2, skipped_status: 4, invalid: 1 };

  async function chooseFile() {
    const sent = [];
    show(admin, [EVERYONE, NOTICES]);
    const others = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => {
      if (path !== `${URL}/import-csv`) return others(path, opts);
      sent.push(Object.fromEntries(opts.body));
      return { ...RESULT, dry_run: opts.body.get('dry_run') === 'true' };
    });
    await screen.findByRole('checkbox', { name: /News, Notices & Bids/ });
    fireEvent.click(screen.getByRole('tab', { name: 'Import CSV' }));
    expect(screen.getByRole('button', { name: 'Preview CSV Import' })).toBeDisabled();
    fireEvent.change(screen.getByLabelText('Mailchimp Export CSV'), { target: { files: [new File(['Email\npat@example.com'], 'people.csv')] } });
    return sent;
  }

  it('shows what would be added before anybody is', async () => {
    const sent = await chooseFile();
    fireEvent.click(screen.getByRole('button', { name: 'Preview CSV Import' }));
    expect(await screen.findByText('Import Preview')).toBeInTheDocument();
    expect(screen.getByText('Preview ready: 3 new subscribers would be added.')).toBeInTheDocument();
    expect(screen.getByText(/^Will add/)).toHaveTextContent('Will add: 3');
    expect(sent).toEqual([expect.objectContaining({ topic: 'notices', dry_run: 'true', consent_confirmed: 'false' })]);
    expect(apiCalls(mockApi, 'GET', `${URL}/audiences`)).toHaveLength(1);
  });

  it('adds people only after staff say that they agreed', async () => {
    const sent = await chooseFile();
    const add = screen.getByRole('button', { name: 'Import Subscribers' });
    expect(add).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox', { name: /Everyone in this file agreed/ }));
    expect(add).toBeEnabled();
    fireEvent.click(add);
    expect(await screen.findByText('Imported 3 new subscribers (2 already subscribed).')).toBeInTheDocument();
    expect(screen.getByText('Import Complete')).toBeInTheDocument();
    expect(sent).toEqual([expect.objectContaining({ topic: 'notices', dry_run: 'false', consent_confirmed: 'true' })]);
    await waitFor(() => expect(apiCalls(mockApi, 'GET', `${URL}/audiences`)).toHaveLength(2));
    expect(screen.getByRole('checkbox', { name: /Everyone in this file agreed/ })).not.toBeChecked();
    expect(add).toBeDisabled();
  });

  it('never offers the list of everyone', async () => {
    await chooseFile();
    expect(screen.getAllByRole('option').map((option) => option.textContent)).toEqual(['News, Notices & Bids']);
  });
});

describe('the weekly digest', () => {
  const COUNCIL = { id: 'group:council', label: 'City Council', kind: 'group', count: 7 };
  const WITH_ITEMS = {
    ...DRAFT,
    sections: [
      { kind: 'announcements', heading: 'Announcements', items: [{ title: 'Leaf pickup', body: 'Starts Monday' }, { title: 'Road work', body: 'Oak St' }] },
      { kind: 'meetings', heading: 'Meetings', items: [{ title: 'Council', when: 'Tuesday 7 pm', status: '' }] },
    ],
  };
  const SENT = { ...DRAFT, id: 6, slug: 'week 0', subject: 'Last week', status: 'sent', sent_at: '2026-01-02T15:00:00Z', recipient_count: 12 };
  let answers;

  async function openTab(digests) {
    answers = {
      [`GET ${URL}/audiences`]: { lists: [NOTICES], groups: [COUNCIL] },
      [`GET ${URL}/digests`]: { digests },
      [`PUT ${URL}/digests/5`]: (opts) => ({ ...WITH_ITEMS, ...JSON.parse(opts.body) }),
      [`POST ${URL}/digests/5/test`]: { ok: true, sent_to: 'clerk@example.com' },
      [`POST ${URL}/digests/5/send`]: { ok: true, slug: 'week-1', recipient_count: 1 },
    };
    serveApi(mockApi, answers);
    render(<NewslettersManagePage me={clerk} />);
    fireEvent.click(await screen.findByRole('tab', { name: `Weekly Digests (${digests.length})` }));
  }

  it('is made from the dates and lists that were chosen, and opened to edit', async () => {
    await openTab([]);
    answers[`POST ${URL}/digests/build`] = { ...WITH_ITEMS, topic: 'notices,group:council' };
    fireEvent.click(screen.getByRole('button', { name: 'Create Digest Draft' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select at least one mailing list');
    expect(apiCalls(mockApi, 'POST', `${URL}/digests/build`)).toHaveLength(0);
    fireEvent.click(screen.getByRole('checkbox', { name: /News, Notices & Bids/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /City Council/ }));
    fireEvent.change(screen.getByLabelText(/^Start Date/), { target: { value: '2026-01-01' } });
    fireEvent.change(screen.getByLabelText(/^End Date/), { target: { value: '2026-01-07' } });
    fireEvent.change(screen.getByLabelText(/^Subject/), { target: { value: ' This week ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Digest Draft' }));
    expect(await screen.findByText('Editing Draft: week-1')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', `${URL}/digests/build`)).toEqual([
      { window_start: '2026-01-01', window_end: '2026-01-07', topic: 'notices,group:council', subject: 'This week', subtitle: '', note: '' },
    ]);
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.getByRole('button', { name: 'Edit Draft' })).toBeInTheDocument();
  });

  it('is saved with only the edited item changed', async () => {
    await openTab([WITH_ITEMS]);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Draft' }));
    fireEvent.change(screen.getByDisplayValue('Oak St'), { target: { value: 'Elm St' } });
    fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'cancelled' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'Remove Item' })[0]);
    fireEvent.click(screen.getByRole('button', { name: '+ Add Meetings' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Draft' }));
    expect(await screen.findByText('Draft saved.')).toBeInTheDocument();
    const [sent] = sentBodies(mockApi, 'PUT', `${URL}/digests/5`);
    expect(sent.topic).toBe('notices');
    expect(sent.sections.map((section) => section.items)).toEqual([
      [{ title: 'Road work', body: 'Elm St' }],
      [{ title: 'Council', when: 'Tuesday 7 pm', status: 'cancelled' }, { title: '', body: '' }],
    ]);
  });

  it('sends every field of each kind of item as typed', async () => {
    const kinds = { announcements: ['Title', 'Body', 'Optional Link URL'], events: ['Title', 'When', 'Location', 'Body'], meetings: ['Title', 'When', 'Body'], note: ['Body'] };
    await openTab([{ ...DRAFT, sections: Object.keys(kinds).map((kind) => ({ kind, heading: kind, items: [{ body: '' }] })) }]);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Draft' }));
    fireEvent.change(screen.getByLabelText('Subject'), { target: { value: 'New subject' } });
    fireEvent.change(screen.getByLabelText('Subtitle'), { target: { value: 'New subtitle' } });
    const items = screen.getAllByRole('button', { name: 'Remove Item' }).map((button) => button.parentElement.parentElement);
    Object.entries(kinds).forEach(([kind, labels], n) => {
      expect([...items[n].querySelectorAll('label')].map((label) => label.textContent).filter((label) => label !== 'Status').sort()).toEqual([...labels].sort());
      labels.forEach((label) => fireEvent.change(within(items[n]).getByLabelText(label), { target: { value: `${kind} ${label}` } }));
    });
    fireEvent.click(screen.getByRole('button', { name: 'Save Draft' }));
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', `${URL}/digests/5`)).toHaveLength(1));
    const [sent] = sentBodies(mockApi, 'PUT', `${URL}/digests/5`);
    expect(sent).toMatchObject({ subject: 'New subject', subtitle: 'New subtitle' });
    expect(sent.sections.map((section) => section.items[0])).toEqual([
      { title: 'announcements Title', body: 'announcements Body', url: 'announcements Optional Link URL' },
      { title: 'events Title', when: 'events When', location: 'events Location', body: 'events Body' },
      { title: 'meetings Title', when: 'meetings When', body: 'meetings Body' },
      { body: 'note Body' },
    ]);
  });

  it('says where a test went and stays open', async () => {
    await openTab([DRAFT]);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Draft' }));
    fireEvent.click(screen.getByRole('button', { name: 'Send Test Email' }));
    expect(await screen.findByText('Test digest sent to clerk@example.com.')).toBeInTheDocument();
    expect(screen.getByText('Editing Draft: week-1')).toBeInTheDocument();
    expect(apiCalls(mockApi, 'POST', `${URL}/digests/5/send`)).toHaveLength(0);
  });

  it('is saved before it is emailed when something was typed, and not sent when that is refused', async () => {
    await openTab([DRAFT]);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Draft' }));
    fireEvent.change(screen.getByLabelText('Subject'), { target: { value: 'Corrected' } });
    const save = answers[`PUT ${URL}/digests/5`];
    answers[`PUT ${URL}/digests/5`] = new Error('Too long');
    fireEvent.click(screen.getByRole('button', { name: 'Send Digest' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Too long');
    expect(screen.getByLabelText('Subject')).toHaveValue('Corrected');
    expect(apiCalls(mockApi, 'POST', `${URL}/digests/5/send`)).toHaveLength(0);

    answers[`PUT ${URL}/digests/5`] = save;
    fireEvent.click(screen.getByRole('button', { name: 'Send Digest' }));
    expect(await screen.findByText('Digest queued for 1 recipient.')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PUT', `${URL}/digests/5`)[1].subject).toBe('Corrected');
    expect(apiCalls(mockApi, 'POST', `${URL}/digests/5/send`)).toHaveLength(1);
  });

  it('closes and is listed as sent once it is sent, and not when sending fails', async () => {
    await openTab([DRAFT]);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Draft' }));
    const send = answers[`POST ${URL}/digests/5/send`];
    answers[`POST ${URL}/digests/5/send`] = new Error('Email is not set up');
    fireEvent.click(screen.getByRole('button', { name: 'Send Digest' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Email is not set up');
    expect(screen.getByText('Editing Draft: week-1')).toBeInTheDocument();
    answers[`POST ${URL}/digests/5/send`] = send;
    answers[`GET ${URL}/digests`] = { digests: [{ ...DRAFT, status: 'sent', recipient_count: 1 }] };
    fireEvent.click(screen.getByRole('button', { name: 'Send Digest' }));
    expect(await screen.findByText('Digest queued for 1 recipient.')).toBeInTheDocument();
    expect(await screen.findByText('Sent (1)')).toBeInTheDocument();
    expect(screen.queryByText('Editing Draft: week-1')).toBeNull();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('links to the public archive only when it is there', async () => {
    await openTab([{ ...SENT, id: 7, archive_public: false }]);
    expect(await screen.findByText('Staff only, not in the public archive')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /View Archive/ })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Edit Draft' })).toBeNull();
  });

  it('shows what was sent and what is a draft', async () => {
    await openTab([SENT, DRAFT]);
    expect(await screen.findByText('Sent (12)')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /View Archive/ })).toHaveAttribute('href', '/api/subscriptions/bulletins/week%200');
    expect(screen.getByText('Draft')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Edit Draft' })).toHaveLength(1);
  });
});

describe('the address of a digest being edited', () => {
  itHasAnAddress({
    base: '/app/newsletters-manage/digests', edit: 'digest-5', show: () => show(admin, [NOTICES, EVERYONE]), form: 'Subtitle',
    press: async () => fireEvent.click(await screen.findByRole('button', { name: /^Edit/ })),
  });
});
