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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse, stubFetch } from '../../../test/fetch.js';
import AgendasPublicTab from '../AgendasPublicTab.jsx';

describe('public agendas', () => {
  const row = (id, title, fields = {}) => ({ id, title, body: 'City Council', meeting_date: '2026-03-01', item_count: 1, minutes_status: 'draft', ...fields });
  let routes;

  beforeEach(() => {
    window.scrollTo = vi.fn();
    routes = { '/api/agendas/boards/public': () => jsonResponse([]), '/api/agendas/public': () => jsonResponse({ items: [row(1, 'March Meeting', { minutes_status: 'approved' }), row(2, 'April Meeting')] }) };
    vi.stubGlobal('fetch', vi.fn(async (path, opts) => (routes[path] ? routes[path](opts) : jsonResponse({ items: [] }))));
  });

  afterEach(() => { vi.unstubAllGlobals(); });

  it('shows a load failure with a retry instead of "none published"', async () => {
    const working = routes['/api/agendas/public'];
    routes['/api/agendas/public'] = () => jsonResponse({ detail: 'Try later' }, 503);
    render(<AgendasPublicTab />);
    expect(await screen.findByText('Try later')).toBeInTheDocument();
    expect(screen.queryByText(/No finalized agendas/)).not.toBeInTheDocument();
    routes['/api/agendas/public'] = working;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('March Meeting')).toBeInTheDocument();
  });

  it('tells an empty search from a city without agendas', async () => {
    render(<AgendasPublicTab />);
    await screen.findByText('March Meeting');
    fireEvent.change(screen.getByLabelText('Search meetings'), { target: { value: 'zebra' } });
    expect(await screen.findByText('No published agendas match your search.')).toBeInTheDocument();
  });

  describe('the address of a board', () => {
    const planning = { name: 'Planning Commission', slug: 'planning-commission' };

    beforeEach(() => {
      routes['/api/agendas/boards/public'] = () => jsonResponse([{ name: 'City Council', slug: 'city-council' }, planning]);
      routes['/api/agendas/public'] = () => jsonResponse({ items: [row(1, 'Council Meeting'), row(2, 'Planning Meeting', { body: planning.name })] });
    });

    it('shows only its meetings, and links to the other boards', async () => {
      const onItemChange = vi.fn();
      render(<AgendasPublicTab initialItemId="planning-commission" onItemChange={onItemChange} />);
      expect(await screen.findByText('Planning Meeting')).toBeInTheDocument();
      await waitFor(() => expect(screen.queryByText('Council Meeting')).toBeNull());
      expect(screen.getByLabelText('Filter by Board')).toHaveValue('Planning Commission');
      const links = within(screen.getByRole('navigation', { name: 'Meetings by board' }));
      expect(links.getByRole('link', { name: 'Planning Commission' })).toHaveAttribute('aria-current', 'page');
      const council = links.getByRole('link', { name: 'City Council' });
      expect(council).toHaveAttribute('href', '/agendas/city-council');
      expect(council).not.toHaveAttribute('aria-current');
      fireEvent.click(council);
      expect(onItemChange).toHaveBeenLastCalledWith('city-council');
      fireEvent.click(links.getByRole('link', { name: 'All Meetings' }));
      expect(onItemChange).toHaveBeenLastCalledWith('');
    });

    it('filters by another board without leaving the page, until an address is opened', async () => {
      const onItemChange = vi.fn();
      const { rerender } = render(<AgendasPublicTab initialItemId="planning-commission" onItemChange={onItemChange} />);
      await screen.findByText('Planning Meeting');
      fireEvent.change(screen.getByLabelText('Filter by Board'), { target: { value: 'City Council' } });
      expect(await screen.findByText('Council Meeting')).toBeInTheDocument();
      expect(screen.queryByText('Planning Meeting')).toBeNull();
      expect(onItemChange).not.toHaveBeenCalled();
      rerender(<AgendasPublicTab initialItemId="" onItemChange={onItemChange} />);
      expect(await screen.findByText('Planning Meeting')).toBeInTheDocument();
      expect(screen.getByLabelText('Filter by Board')).toHaveValue('');
    });

    it('does not say so when the boards could not be loaded', async () => {
      routes['/api/agendas/boards/public'] = () => jsonResponse({ detail: 'Try later' }, 503);
      render(<AgendasPublicTab initialItemId="planning-commission" />);
      expect(await screen.findByText('Try later')).toBeInTheDocument();
      expect(screen.queryByText('That board was not found.')).toBeNull();
    });

    it('says that there is no such board', async () => {
      render(<AgendasPublicTab initialItemId="no-such-board" />);
      expect(await screen.findByText('That board was not found.')).toBeInTheDocument();
      expect(screen.queryByText('That meeting was not found.')).toBeNull();
    });
  });

  it('puts the next meeting first and keeps past ones closed', async () => {
    routes['/api/agendas/public'] = () => jsonResponse({ items: [
      row(3, 'Later Meeting', { meeting_date: '2099-05-01', upcoming: true }),
      row(2, 'Evening Meeting', { meeting_date: '2099-04-01', meeting_time: '6:00 PM', upcoming: true }),
      row(4, 'Morning Meeting', { meeting_date: '2099-04-01', meeting_time: '09:00', upcoming: true }),
      row(1, 'Old Meeting'),
    ] });
    render(<AgendasPublicTab />);
    expect(await screen.findByText('Next meeting:')).toBeInTheDocument();
    expect(screen.getByText('Next meeting:').parentElement).toHaveTextContent('Morning Meeting');
    const upcoming = screen.getByRole('table', { name: 'Upcoming meeting agendas' });
    const titles = [...upcoming.querySelectorAll('tbody tr')].map((tr) => tr.textContent.match(/(Morning|Evening|Later) Meeting/)[0]);
    expect(titles).toEqual(['Morning Meeting', 'Evening Meeting', 'Later Meeting']);
    expect(screen.queryByText('Old Meeting')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Show past meetings (1)' }));
    expect(screen.getByRole('table', { name: 'Past meeting agendas and minutes' })).toHaveTextContent('Old Meeting');
  });

  it('marks a cancelled meeting, and names the one after it as next', async () => {
    routes['/api/agendas/public'] = () => jsonResponse({ items: [
      row(2, 'Morning Meeting', { meeting_date: '2099-04-01', upcoming: true, cancelled_at: '2099-03-01T00:00:00Z' }),
      row(3, 'Later Meeting', { meeting_date: '2099-05-01', upcoming: true }),
    ] });
    render(<AgendasPublicTab />);
    expect((await screen.findByText('Next meeting:')).parentElement).toHaveTextContent('Later Meeting');
    expect(screen.getByText('Cancelled').closest('tr')).toHaveTextContent('Morning Meeting');
  });

  it('shows past meetings ten at a time, and opens them for a search', async () => {
    const old = Array.from({ length: 12 }, (_, n) => row(n + 10, `Old Meeting ${n}`));
    routes['/api/agendas/public'] = () => jsonResponse({ items: [row(1, 'Coming Meeting', { upcoming: true }), ...old] });
    render(<AgendasPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Show past meetings (12)' }));
    const rows = () => screen.getByRole('table', { name: 'Past meeting agendas and minutes' }).querySelectorAll('tbody tr');
    expect(rows()).toHaveLength(10);
    fireEvent.click(screen.getByRole('button', { name: 'Hide past meetings' }));
    expect(screen.queryByText('Old Meeting 1')).not.toBeInTheDocument();
  });

  it('opens past meetings when somebody searches', async () => {
    routes['/api/agendas/public'] = () => jsonResponse({ items: [row(1, 'Coming Meeting', { upcoming: true }), row(2, 'Old Meeting')] });
    render(<AgendasPublicTab />);
    await screen.findByRole('button', { name: 'Show past meetings (1)' });
    fireEvent.change(screen.getByLabelText('Search meetings'), { target: { value: 'old' } });
    expect(screen.getByText('Old Meeting')).toBeInTheDocument();
  });

  it('explains that comments and sign-ups are closed for a past meeting', async () => {
    routes['/api/agendas/public/1'] = () => jsonResponse(row(1, 'March Meeting', { items: [], public_comments: [], comments_open: false, speakers_open: false }));
    render(<AgendasPublicTab me={{ id: 1, username: 'pat' }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Items & Comments for March Meeting' }));
    expect(await screen.findByText(/Written comments closed when this meeting started/)).toBeInTheDocument();
    expect(screen.getByText('This meeting is over, so speaker sign-up is closed.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Submit Public Comment' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign Up to Speak' })).not.toBeInTheDocument();
  });

  it('links minutes only once they are approved', async () => {
    render(<AgendasPublicTab />);
    expect(await screen.findByRole('link', { name: /^Minutes\s*for March Meeting/ })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Minutes.*April Meeting/ })).not.toBeInTheDocument();
  });

  it('says what each document link opens, how large it is and whether it opens a tab', async () => {
    routes['/api/agendas/public'] = () => jsonResponse({ items: [row(1, 'March Meeting', { pdf_sizes: { packet: 4404019 } })] });
    render(<AgendasPublicTab />);
    const packet = await screen.findByRole('link', { name: /^Full Packet\s*for March Meeting \(PDF, 4\.2 MB\)\s*\(opens in new tab\)$/ });
    expect(packet).toHaveAttribute('target', '_blank');
    expect(packet).toHaveTextContent('↗');
    expect(screen.getByRole('link', { name: /^Summary\s*for March Meeting \(PDF\)/ })).toBeInTheDocument();
    const download = screen.getByRole('link', { name: /^Download Packet\s*for March Meeting \(PDF, 4\.2 MB\)$/ });
    expect(download).not.toHaveAttribute('target');
  });

  it('offers only the public documents of a meeting for an accessible version', async () => {
    render(<AgendasPublicTab />);
    const labels = async (title) => {
      fireEvent.click(await screen.findByRole('button', { name: new RegExp(`accessible version of ${title}`) }));
      const found = [...screen.getByRole('combobox', { name: /Which document/ }).options].map((o) => o.text);
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
      return found;
    };
    expect(await labels('March Meeting')).toEqual(['Choose a document', 'Full packet', 'Summary (agenda only)', 'Minutes']);
    expect(await labels('April Meeting')).toEqual(['Choose a document', 'Full packet', 'Summary (agenda only)']);
  });

  it('offers no summary of a packet that was made elsewhere, in the list or for the request', async () => {
    routes['/api/agendas/public'] = () => jsonResponse({ items: [row(1, 'March Meeting', { has_uploaded_packet: true })] });
    render(<AgendasPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: /accessible version of March Meeting/ }));
    // With one document left there is nothing to choose.
    expect(screen.queryByRole('combobox', { name: /Which document/ })).toBeNull();
    expect(screen.queryByRole('link', { name: /^Summary/ })).toBeNull();
  });

  it('links to the archive for an archived packet', async () => {
    routes['/api/pdf/public/companions?source_type=agenda_packet,agenda_minutes'] = () => jsonResponse({ items: [], updating: [], archived: [{ source_type: 'agenda_packet', source_id: 2, url: '/entry-2' }] });
    render(<AgendasPublicTab />);
    const link = await screen.findByRole('link', { name: /Full Packet in the document archive/ });
    expect(link).toHaveAttribute('href', '/entry-2');
    expect(link.closest('tr')).toHaveTextContent('April Meeting');
  });

  it('lets the commenter see and change the public name before posting', async () => {
    let sent;
    routes['/api/agendas/public/1'] = () => jsonResponse(row(1, 'March Meeting', { items: [], comments: [] }));
    routes['/api/agendas/public/1/comments'] = (opts) => {
      sent = JSON.parse(opts.body);
      return jsonResponse({ id: 9, author_name: sent.author_name, body: sent.body, created_at: '2026-03-01T00:00:00Z' }, 201);
    };
    render(<AgendasPublicTab initialItemId="1" me={{ id: 5, username: 'pat@example.com', first_name: 'Pat', last_name: 'Doe', role: 'applicant' }} />);
    const name = await screen.findByLabelText('Name shown publicly (required)');
    expect(name).toHaveValue('Pat Doe');
    fireEvent.change(screen.getByLabelText('Public comment for the record (required)'), { target: { value: 'Fix the road' } });
    fireEvent.change(name, { target: { value: 'P. Doe' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Public Comment' }));
    await waitFor(() => expect(sent).toMatchObject({ author_name: 'P. Doe', body: 'Fix the road' }));
  });

  it('marks the name that the city refuses, and moves to it', async () => {
    routes['/api/agendas/public/1'] = () => jsonResponse(row(1, 'March Meeting', { items: [], comments: [] }));
    routes['/api/agendas/public/1/comments'] = () => jsonResponse({
      detail: [{ loc: ['body', 'author_name'], msg: 'Please enter a name using letters only.', type: 'value_error' }],
    }, 400);
    render(<AgendasPublicTab initialItemId="1" me={{ id: 5, username: 'pat@example.com', first_name: 'Pat', last_name: 'Doe', role: 'applicant' }} />);
    const name = await screen.findByLabelText('Name shown publicly (required)');
    fireEvent.change(name, { target: { value: 'Pat 1' } });
    fireEvent.change(screen.getByLabelText('Public comment for the record (required)'), { target: { value: 'Fix the road' } });
    fireEvent.click(screen.getByRole('button', { name: 'Submit Public Comment' }));
    await waitFor(() => expect(name).toHaveFocus());
    expect(name).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByRole('alert')).toHaveTextContent('Name shown publicly: Please enter a name using letters only.');
  });

  it('shows the calendar date of the meeting and ignores a late answer for another agenda', async () => {
    let finishFirst;
    routes['/api/agendas/public/1'] = () => new Promise((resolve) => { finishFirst = () => resolve(jsonResponse(row(1, 'March Meeting', { items: [] }))); });
    routes['/api/agendas/public/2'] = () => jsonResponse(row(2, 'April Meeting', { meeting_date: '2026-04-01', items: [] }));
    const { rerender } = render(<AgendasPublicTab initialItemId="1" />);
    await waitFor(() => expect(finishFirst).toBeTruthy());
    rerender(<AgendasPublicTab initialItemId="2" />);
    expect(await screen.findByRole('heading', { name: 'April Meeting' })).toBeInTheDocument();
    finishFirst();
    await new Promise((r) => { setTimeout(r, 0); });
    expect(screen.getByRole('heading', { name: 'April Meeting' })).toBeInTheDocument();
    expect(screen.getByText(`City Council · 1 Apr 2026`)).toBeInTheDocument();
  });
});

describe('meeting recording', () => {
  const meeting = {
    id: 3, title: 'May meeting', body: 'City Council', meeting_date: '2026-05-01', media_type: 'video',
    media_url: 'https://media.example.org/may.mp4', has_captions: true, has_transcript: true,
  };

  beforeEach(() => {
    stubFetch({
      '/api/agendas/public': { items: [meeting] },
      '/api/agendas/public/3': { ...meeting, media_transcript: 'Mayor: welcome.', items: [] },
      '/api/agendas/public/3/comments': { items: [] },
    });
  });

  afterEach(() => vi.unstubAllGlobals());

  it('plays a video file with a caption track and offers the transcript', async () => {
    const { container } = render(<AgendasPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Watch Video for May meeting' }));
    const track = container.querySelector('video track');
    expect(track.getAttribute('kind')).toBe('captions');
    expect(track.getAttribute('src')).toBe('/api/agendas/public/3/captions.vtt');
    expect(screen.getByText('Read transcript')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('Mayor: welcome.')).toBeInTheDocument());
  });
});
