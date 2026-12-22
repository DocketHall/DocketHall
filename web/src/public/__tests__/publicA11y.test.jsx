import React, { useState } from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import CustomFieldsRenderer from '../../core/CustomFieldsRenderer.jsx';
import Pagination from '../../core/Pagination.jsx';
import PublicAiAssistant from '../../core/PublicAiAssistant.jsx';
import { HeaderSearchOverlay } from '../../core/PublicChrome.jsx';
import RequestAccessibleVersionButton from '../../core/RequestAccessibleVersionButton.jsx';
import BlogPublicTab from '../../modules/blog/BlogPublicTab.jsx';
import { PublicFooter } from '../../core/PublicChrome.jsx';
import { RecordsPublicTab } from '../CivicRecordsPublicTabs.jsx';
import CalendarPublicTab from '../CalendarPublicTab.jsx';
import ComplaintsPublicTab from '../ComplaintsPublicTab.jsx';
import LiveVotingBoardModal from '../LiveVotingBoardModal.jsx';
import { FormsPublicTab } from '../PagesAndFormsPublicTabs.jsx';

const ok = (body) => ({ ok: true, status: 200, json: async () => body, headers: { get: () => null } });

/** Answers by the longest matching URL prefix. */
function stubFetch(routes) {
  const fn = vi.fn(async (url, opts) => {
    const key = Object.keys(routes).filter((k) => String(url).startsWith(k)).sort((a, b) => b.length - a.length)[0];
    if (!key) return ok({});
    const v = routes[key];
    return typeof v === 'function' ? v(url, opts) : ok(v);
  });
  vi.stubGlobal('fetch', fn);
  return fn;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  sessionStorage.clear();
  document.title = '';
});

describe('accessible version requests (DOC-20)', () => {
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
      '/api/pdf/public/remediation-requests': () => ({ ...ok({ detail: 'Enter a valid email address.' }), ok: false, status: 400 }),
    });
    open();
    fireEvent.click(screen.getByRole('button', { name: 'Submit Request' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a valid email address.');
    expect(screen.getByLabelText('Phone (optional)')).toBeInTheDocument();
  });
});

describe('public record files', () => {
  const file = (id, extra) => ({ id, filename: `file${id}.pdf`, size_bytes: 10, web_page_url: '', web_only: false, archived: false, ...extra });
  const page = (id) => `/api/pdf/public/companions/record/${id}?format=html`;

  it('puts the web page first, hides a retired PDF and labels archived and updating files', async () => {
    stubFetch({
      '/api/records/public': [{
        id: 1,
        category: 'Policy',
        title: 'Policy',
        files: [file(1, { web_page_url: page(1) }), file(2, { web_page_url: page(2), web_only: true }), file(3, { archived: true }), file(4)],
      }],
      '/api/pdf/public/companions': { items: [], updating: [{ source_type: 'record', source_id: 4 }] },
    });
    render(<RecordsPublicTab />);
    expect(await screen.findByText('Accessible version being updated')).toBeInTheDocument();
    const hrefs = screen.getAllByRole('link').map((a) => a.getAttribute('href'));
    expect(hrefs.indexOf(page(1))).toBeLessThan(hrefs.indexOf('/api/records/public/files/1/download'));
    expect(hrefs).toContain(page(2));
    expect(hrefs).not.toContain('/api/records/public/files/2/download');
    expect(screen.getByText('Archived')).toHaveTextContent('file3.pdf');
    expect(screen.getByRole('link', { name: 'Document archive' })).toHaveAttribute('href', '/api/pdf/public/archive?format=html');
  });

  it('links the document archive in the footer', () => {
    render(<PublicFooter branding={{}} />);
    expect(screen.getByRole('link', { name: 'Document Archive' })).toHaveAttribute('href', '/api/pdf/public/archive?format=html');
  });
});

describe('focus is kept (PUB-02)', () => {
  it('leaves the end pagination button focusable', () => {
    const onPageChange = vi.fn();
    render(<Pagination page={3} totalPages={3} totalItems={60} pageSize={25} onPageChange={onPageChange} />);
    const next = screen.getByRole('button', { name: /Next/ });
    expect(next).not.toBeDisabled();
    expect(next).toHaveAttribute('aria-disabled', 'true');
    fireEvent.click(next);
    expect(onPageChange).not.toHaveBeenCalled();
  });

  it('keeps focus on the assistant input and reads the finished answer once (PUB-20)', async () => {
    const chunks = [
      'event: delta\ndata: {"text":"City Hall is "}\n\n',
      'event: delta\ndata: {"text":"**open** today."}\n\n',
      'event: done\ndata: {}\n\n',
    ].map((c) => new TextEncoder().encode(c));
    stubFetch({
      '/api/ai/public/status': { enabled: true, configured: true },
      '/api/ai/public/command/stream': () => ({
        ok: true,
        body: { getReader: () => ({ read: async () => (chunks.length ? { value: chunks.shift(), done: false } : { done: true }) }) },
      }),
    });
    render(<PublicAiAssistant embedded />);
    const input = await screen.findByLabelText('Ask a question about city services');
    fireEvent.change(input, { target: { value: 'Is City Hall open?' } });
    input.focus();
    fireEvent.submit(input.closest('form'));
    expect(input).not.toBeDisabled();
    await waitFor(() => expect(screen.getByTestId('public-ai-status')).toHaveTextContent('City Hall is open today.'));
    expect(input).toHaveFocus();
    expect(screen.getByTestId('public-ai-panel').querySelector('[aria-live]')).toBeNull();
  });
});

describe('header search (PUB-07, PUB-18, PUB-01)', () => {
  function Harness() {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" onClick={() => setOpen(true)}>Open search</button>
        <HeaderSearchOverlay open={open} onClose={() => setOpen(false)} />
      </>
    );
  }

  it('explains a short term and returns focus when closed with Escape', () => {
    render(<Harness />);
    const opener = screen.getByRole('button', { name: 'Open search' });
    opener.focus();
    fireEvent.click(opener);
    const input = screen.getByRole('searchbox');
    expect(input).toHaveFocus();
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true');
    fireEvent.submit(input.closest('form'));
    expect(screen.getByRole('alert')).toHaveTextContent('at least 2 characters');
    fireEvent.keyDown(document.activeElement, { key: 'Escape' });
    expect(opener).toHaveFocus();
  });
});

describe('errors name the field (PUB-07, PUB-08)', () => {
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
    expect(away).toHaveFocus();
    expect(screen.getByLabelText(/^Your Name/)).not.toHaveAttribute('aria-invalid');
    expect(screen.getByLabelText(/^Email/)).not.toHaveAttribute('aria-invalid');
    expect(document.title).toContain('House watch');
  });

  it('exposes required choices and help text', () => {
    render(<CustomFieldsRenderer fields={form.fields} value={{}} onChange={() => {}} />);
    const group = screen.getByRole('group', { name: /Pets at home.*\(required\)/ });
    expect(group).toHaveAccessibleDescription('Pick one.');
    expect(screen.getByRole('radio', { name: 'Dog' })).toBeRequired();
    expect(screen.getByRole('heading', { name: 'Form Details' })).toBeInTheDocument();
  });
});

describe('opening and closing views (PUB-01, PUB-03)', () => {
  it('moves focus to a blog post and back to the button that opened it', async () => {
    const post = { id: 2, slug: 'spring', title: 'Spring cleanup', body: 'Text', tags: [], effective_comment_policy: 'disabled', computed_status: 'published' };
    stubFetch({
      '/api/blog/public': { posts: [post], categories: [], tags: [] },
      '/api/blog/public/posts/spring': { post, comments: [] },
    });
    function Routed() {
      const [slug, setSlug] = useState('');
      return <BlogPublicTab initialPostSlug={slug} onSlugChange={setSlug} />;
    }
    render(<Routed />);
    const open = await screen.findByRole('button', { name: 'Read Full Post: Spring cleanup' });
    open.focus();
    fireEvent.click(open);
    await screen.findByRole('button', { name: /Back to All Posts/ });
    await screen.findByText('Copy Link');
    await waitFor(() => expect(screen.queryByText('Loading article…')).not.toBeInTheDocument());
    const heading = screen.getByRole('heading', { name: 'Spring cleanup' });
    await waitFor(() => expect(heading).toHaveFocus());
    expect(document.title).toContain('Spring cleanup');
    fireEvent.click(screen.getByRole('button', { name: /Back to All Posts/ }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Read Full Post: Spring cleanup' })).toHaveFocus());
  });

  it('focuses the complaint panel and returns to the complaint on close', async () => {
    stubFetch({
      '/api/complaints/public-log': { items: [{ id: 5, complaint_number: 'COM-1', status: 'received', conduct_description: 'Noise' }] },
    });
    render(<ComplaintsPublicTab me={null} onRequireAuth={() => {}} />);
    const trigger = await screen.findByRole('button', { name: 'COM-1' });
    trigger.focus();
    fireEvent.click(trigger);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'COM-1' })).toHaveFocus());
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'COM-1' })).toHaveFocus());
  });
});

describe('calendar (PUB-04)', () => {
  it('is a table of the month, and a chosen day lists everything on it', async () => {
    const now = new Date();
    const day = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-15`;
    stubFetch({
      '/api/calendar/public': {
        facilities: [],
        items: [{ uid: 'r1', event_date: day, kind: 'reservation', category: 'Pavilion', title: 'Private rental of the pavilion' }],
      },
    });
    render(<CalendarPublicTab />);
    const table = await screen.findByRole('table', { name: /^Events in / });
    expect(table.querySelectorAll('th[scope="col"]')).toHaveLength(7);
    fireEvent.click(screen.getByRole('button', { name: `15 Tuesday — ${day}, 1 event(s)` }));
    expect(screen.getByRole('region', { name: /15/ })).toHaveTextContent('Booked: Private rental of the pavilion — Pavilion');
  });
});

describe('names and announcements (PUB-17, PUB-19)', () => {
  it('names the facility on each Select button', async () => {
    stubFetch({ '/api/calendar/public': { facilities: [{ id: 1, name: 'Village Hall', daily_fee: '$50' }], items: [] } });
    render(<CalendarPublicTab />);
    const select = await screen.findByRole('button', { name: /^Select(ed)? Village Hall$/ });
    fireEvent.click(select);
    expect(select).toHaveAttribute('aria-pressed', 'true');
  });

  it('announces the next item and each vote on the voting board', async () => {
    let board = { active_item: { position: 1, title: 'Roll call', minutes_roll_call: [] } };
    stubFetch({ '/api/agendas/public/3/live-board': () => ok(board) });
    render(<LiveVotingBoardModal agendaId={3} open onClose={() => {}} />);
    const region = screen.getByTestId('board-announcement');
    await screen.findByText('Roll call');
    expect(region).toHaveTextContent('');
    board = { active_item: { position: 2, title: 'Budget', minutes_roll_call: [] } };
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Refresh' })); });
    await waitFor(() => expect(region).toHaveTextContent('Now on item 2: Budget.'));
    board = { active_item: { position: 2, title: 'Budget', minutes_roll_call: [{ member: 'Ng', vote: 'aye' }] } };
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Refresh' })); });
    await waitFor(() => expect(region).toHaveTextContent('Ng voted aye.'));
  });
});
