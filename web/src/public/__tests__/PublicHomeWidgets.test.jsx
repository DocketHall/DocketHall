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
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reply } from '../../test/fetch.js';
import { GlobalSearchBar, LatestBlogPreviewCard, TransparencySnapshotBar } from '../PublicHomeWidgets.jsx';
import NotifyMeCard from '../homeWidgets/NotifyMeCard.jsx';

describe('NotifyMeCard and search failures', () => {
  let routes;
  const facility = { id: 1, name: 'Hall', daily_fee: '$50.00', hourly_fee: '' };

  beforeEach(() => {
    history.replaceState(null, '', '/');
    sessionStorage.clear();
    routes = {
      '/api/payments/config': reply({ enabled: true }),
      '/api/calendar/public': reply({ facilities: [facility], items: [], booked_slots: [] }),
      '/api/calendar/programs/public': reply([]),
    };
    vi.stubGlobal('fetch', vi.fn(async (url) => routes[url.split('?')[0]] || reply({ detail: 'Not found' }, 404)));
  });

  afterEach(() => vi.unstubAllGlobals());

  it('offers email alerts only and reports an email that was not sent', async () => {
    routes['/api/subscriptions/topics'] = reply({ topics: [{ id: 'agendas', label: 'Agendas' }] });
    routes['/api/subscriptions/subscribe'] = reply({ email_sent: false, message: 'The confirmation email could not be sent.' });
    render(<NotifyMeCard />);
    const email = await screen.findByRole('textbox');
    expect(screen.queryByText(/SMS|text message/i)).toBeNull();
    fireEvent.change(email, { target: { value: 'resident@example.com' } });
    const topic = screen.getByRole('checkbox', { name: 'Agendas' });
    expect(topic).not.toBeChecked();
    fireEvent.submit(email.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent(/^Alert topics: Please select at least one alert topic\.$/);
    await waitFor(() => expect(topic).toHaveFocus());
    expect(fetch.mock.calls.some(([url]) => url.includes('/subscribe'))).toBe(false);
    fireEvent.click(topic);
    fireEvent.submit(email.closest('form'));
    expect(await screen.findByText(/could not be sent/)).toHaveAttribute('role', 'alert');
    expect(email).toHaveValue('resident@example.com');
  });

  it('fills in the signed-in person\'s email, even when that arrives late, and keeps what was typed', async () => {
    routes['/api/subscriptions/topics'] = reply({ topics: [{ id: 'agendas', label: 'Agendas' }] });
    const { rerender } = render(<NotifyMeCard />);
    const email = await screen.findByRole('textbox');
    rerender(<NotifyMeCard me={{ email: 'pat@example.com' }} />);
    expect(email).toHaveValue('pat@example.com');
    fireEvent.change(email, { target: { value: 'other@example.com' } });
    rerender(<NotifyMeCard me={{ email: 'pat@example.org' }} />);
    expect(email).toHaveValue('other@example.com');
  });

  it('empties the email after a sign-up and keeps the topics', async () => {
    routes['/api/subscriptions/topics'] = reply({ topics: [{ id: 'agendas', label: 'Agendas' }, { id: 'notices', label: 'Notices' }] });
    routes['/api/subscriptions/subscribe'] = reply({ message: 'Check your email.' });
    render(<NotifyMeCard me={{ email: 'pat@example.com' }} />);
    const email = await screen.findByRole('textbox');
    fireEvent.click(screen.getByRole('checkbox', { name: 'Notices' }));
    fireEvent.submit(email.closest('form'));
    expect(await screen.findByText('Check your email.')).toBeInTheDocument();
    const [, sent] = fetch.mock.calls.find(([url]) => url.includes('/subscribe'));
    expect(JSON.parse(sent.body)).toEqual({ email: 'pat@example.com', topics: ['notices'] });
    await waitFor(() => expect(email).toHaveValue(''));
    expect(screen.getByRole('checkbox', { name: 'Notices' })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Agendas' })).not.toBeChecked();
  });

  it('takes a person who came from My Account to the form', async () => {
    routes['/api/subscriptions/topics'] = reply({ topics: [{ id: 'agendas', label: 'Agendas' }] });
    const first = render(<NotifyMeCard />);
    await screen.findByRole('textbox');
    expect(document.activeElement).toBe(document.body);
    first.unmount();
    history.replaceState(null, '', '/?alerts');
    render(<NotifyMeCard />);
    await waitFor(() => expect(screen.getByRole('heading')).toHaveFocus());
  });

  it('marks the field an alert sign-up was refused for', async () => {
    routes['/api/subscriptions/topics'] = reply({ topics: [{ id: 'agendas', label: 'Agendas' }] });
    routes['/api/subscriptions/subscribe'] = reply({ detail: [{ loc: ['body', 'email'], msg: 'Enter a valid email address.' }] }, 422);
    render(<NotifyMeCard />);
    const email = await screen.findByRole('textbox');
    const topic = screen.getByRole('checkbox', { name: 'Agendas' });
    fireEvent.click(topic);
    fireEvent.change(email, { target: { value: 'pat@example' } });
    fireEvent.submit(email.closest('form'));
    await waitFor(() => expect(email).toHaveAttribute('aria-invalid', 'true'));
    await waitFor(() => expect(email).toHaveFocus());

    fireEvent.click(topic);
    fireEvent.submit(email.closest('form'));
    expect(await screen.findByText('Please select at least one alert topic.')).toBeInTheDocument();
    await waitFor(() => expect(topic).toHaveFocus());
  });

  it('says when search is not available', async () => {
    routes['/api/public/search'] = reply({ detail: 'Busy' }, 503);
    render(<GlobalSearchBar />);
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'trash' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByText(/Search is not available right now: Busy/)).toBeInTheDocument();
  });
});

describe('GlobalSearchBar', () => {
  beforeEach(() => { history.replaceState(null, '', '/'); });
  afterEach(() => {
    vi.unstubAllGlobals();
    history.replaceState(null, '', '/');
  });

  it('shows the last search again after Back or a refresh, until it is cleared', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply({ results: [{ module_id: 'pages', module_label: 'Pages', title: 'Trash pickup', tab: 'pages' }] })));
    history.replaceState(null, '', '/?lang=en');
    const first = render(<GlobalSearchBar onSelectTab={() => {}} />);
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'trash & snow' } });
    fireEvent.click(screen.getByRole('button', { name: 'Search' }));
    await screen.findByText('Trash pickup');
    first.unmount();

    render(<GlobalSearchBar onSelectTab={() => {}} />);
    expect(await screen.findByText('Trash pickup')).toBeInTheDocument();
    expect(screen.getByRole('searchbox')).toHaveValue('trash & snow');
    expect(fetch.mock.calls.map(([url]) => url)).toEqual(Array(2).fill('/api/public/search?q=trash%20%26%20snow'));
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }));
    expect(location.search).toBe('?lang=en');
  });

  it('stops at the length that the server takes, also for a search in the address', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply({ results: [] })));
    history.replaceState(null, '', `/?search=${'a'.repeat(201)}`);
    render(<GlobalSearchBar onSelectTab={() => {}} />);
    await waitFor(() => expect(fetch).toHaveBeenCalledWith(`/api/public/search?q=${'a'.repeat(200)}`, expect.anything()));
    expect(screen.getByRole('searchbox')).toHaveAttribute('maxlength', '200');
    await screen.findByText(/No matching public items/);
  });

  it('GlobalSearchBar keeps Search button enabled and announces short-query hint', () => {
    render(<GlobalSearchBar onSelectTab={() => {}} />);
    const searchBtn = screen.getByRole('button', { name: /Search/i });
    expect(searchBtn).not.toBeDisabled();

    fireEvent.click(searchBtn);
    expect(screen.getByRole('status')).toHaveTextContent(/at least 2 characters/i);
  });
});

describe('home page parts that cannot be loaded', () => {
  afterEach(() => vi.unstubAllGlobals());

  const show = (status) => {
    vi.stubGlobal('fetch', vi.fn(async () => reply({ detail: 'No' }, status)));
    render(
      <>
        <TransparencySnapshotBar onSelectTab={() => {}} />
        <NotifyMeCard />
        <LatestBlogPreviewCard enabled onOpenPost={() => {}} onViewAll={() => {}} />
      </>,
    );
  };

  it('says which parts are missing after a server fault', async () => {
    show(500);
    expect(await screen.findByText(/City statistics could not be loaded/)).toBeInTheDocument();
    expect(await screen.findByText(/Email alert sign-up could not be loaded/)).toBeInTheDocument();
    expect(await screen.findByText(/Recent blog posts could not be loaded/)).toBeInTheDocument();
  });

  it('stays quiet about parts the city has turned off', async () => {
    show(404);
    await act(async () => {});
    expect(screen.queryByText(/could not be loaded/)).toBeNull();
  });
});

describe('the latest blog posts on the home page', () => {
  afterEach(() => vi.unstubAllGlobals());

  const show = async (post) => {
    vi.stubGlobal('fetch', vi.fn(async () => reply({ posts: [{ id: 1, slug: 'a', title: 'A post', tags: [], lead_in: '', body: '', ...post }] })));
    render(<LatestBlogPreviewCard enabled onOpenPost={() => {}} onViewAll={() => {}} />);
    await screen.findByText('A post');
  };

  it('shows the start of a post that has no summary', async () => {
    await show({ body: '## Hello\n\nSee the [new dock](/gallery).' });
    expect(screen.getByText('Hello See the new dock.')).toBeInTheDocument();
  });

  it('shows the picture of a post that is only a picture', async () => {
    await show({ body: '![The city logo](/api/gallery/public/photos/1/image)' });
    expect(screen.getByRole('img', { name: 'The city logo' })).toBeInTheDocument();
  });
});

it('keeps the pictures of blog cards small, so that cards without one are not left mostly empty', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => reply({ posts: [{ id: 1, slug: 'a', title: 'Picnic', tags: [], has_image: true, image_url: '/a.png', image_alt: 'Picnic table' }] })));
  render(<LatestBlogPreviewCard enabled onOpenPost={() => {}} onViewAll={() => {}} />);
  expect(await screen.findByRole('img', { name: 'Picnic table' })).toHaveClass('blog-card-img');
  vi.unstubAllGlobals();
});

it('opens the file of a result at the page that has the words', async () => {
  history.replaceState(null, '', '/');
  const hit = { module_id: 'agendas', module_label: 'Agenda', title: 'March meeting', subtitle: 'The culvert', tab: 'agendas', slug: '4' };
  const results = [{ ...hit, file_url: '/api/agendas/public/4/packet.pdf#page=3', file_name: 'Packet, page 3' }, { ...hit, title: 'May meeting' }];
  vi.stubGlobal('fetch', vi.fn(async () => reply({ query: 'culvert', results })));
  render(<GlobalSearchBar onSelectTab={() => {}} />);
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'culvert' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search' }));
  const link = await screen.findByRole('link');
  expect(link).toHaveAttribute('href', '/api/agendas/public/4/packet.pdf#page=3');
  expect(link).toHaveTextContent('Open Packet, page 3 of March meeting');
  vi.unstubAllGlobals();
});
