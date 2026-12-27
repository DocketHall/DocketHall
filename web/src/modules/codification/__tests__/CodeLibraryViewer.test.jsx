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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import CodeLibraryViewer from '../CodeLibraryViewer.jsx';

const section = (id, number, title) => ({ id, section_number: number, title, body: `Text of ${number}.`, children: [] });
const chapters = [{ id: 1, code_prefix: '1XX', title: 'General', sections: [section(11, '101', 'Purpose'), section(12, '102', 'Penalty')] }];

let codeOk;

beforeEach(() => {
  codeOk = true;
  Element.prototype.scrollIntoView = vi.fn();
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
    if (String(url).startsWith('/api/pdf/')) return new Response(JSON.stringify({ items: [], archived: [{ source_type: 'codification', source_id: 12, url: '/entry-12' }] }));
    return codeOk ? new Response(JSON.stringify({ chapters })) : new Response('{}', { status: 503 });
  });
});
afterEach(() => {
  vi.restoreAllMocks();
  window.history.replaceState(null, '', '/');
});

const sectionHeading = (number) => screen.findByRole('heading', { name: new RegExp(`^Sec\\. ${number}\\.`) });

async function goTo(url) {
  await act(async () => {
    window.history.replaceState(null, '', url);
    fireEvent.popState(window);
  });
}

describe('public City Code reader', () => {
  it.each([
    ['standalone', true, '/code', '/code?sec=101', '/code?ch=1XX'],
    ['site tab', false, '/codification', '/codification/101', '/codification/1XX'],
  ])('follows Back and Forward (%s)', async (_name, standalone, home, sectionUrl, chapterUrl) => {
    window.history.replaceState(null, '', sectionUrl);
    render(<CodeLibraryViewer standalone={standalone} />);
    await sectionHeading('101');
    await goTo(chapterUrl);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'General' })).toHaveFocus());
    await goTo(home);
    expect(await screen.findByRole('heading', { name: 'Municipal Code of Ordinances' })).toBeInTheDocument();
    await goTo(sectionUrl);
    await sectionHeading('101');
  });

  it.each([
    [true, '/code/999'], [true, '/code?sec=999'], [true, '/code?ch=999'], [false, '/codification/999'],
  ])('says that what the address names was not found (standalone %s, %s)', async (standalone, url) => {
    window.history.replaceState(null, '', url);
    render(<CodeLibraryViewer standalone={standalone} />);
    expect(await screen.findByText('That part of the City Code was not found.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /§ 101 Purpose/ }));
    await sectionHeading('101');
    expect(window.location.pathname + window.location.search).toBe(standalone ? '/code?sec=101' : '/codification/101');
    fireEvent.click(screen.getAllByRole('button', { name: /Code/ })[0]);
    expect(screen.queryByText(/was not found/)).toBeNull();
  });

  it('opens a section named after /code/', async () => {
    window.history.replaceState(null, '', '/code/101');
    render(<CodeLibraryViewer standalone />);
    await sectionHeading('101');
  });

  it.each([
    ['one section', '/code?sec=102'],
    ['the whole chapter', '/code?ch=1XX'],
  ])('marks text that is not in effect yet (%s)', async (_view, url) => {
    const [first, second] = chapters[0].sections;
    Object.assign(first, { effective_date: '2020-01-02' });
    Object.assign(second, { effective_date: '2099-01-02' });
    window.history.replaceState(null, '', url);
    render(<CodeLibraryViewer standalone />);
    expect(await screen.findByText('Not in effect yet.')).toBeInTheDocument();
    expect(screen.getAllByText('Not in effect yet.')).toHaveLength(1);
    delete first.effective_date;
    delete second.effective_date;
  });

  it('moves focus to the heading of an opened section', async () => {
    window.history.replaceState(null, '', '/code?sec=101');
    render(<CodeLibraryViewer standalone />);
    await sectionHeading('101');
    fireEvent.click(screen.getByRole('button', { name: /Sec\. 102: Penalty/ }));
    const opened = await sectionHeading('102');
    await waitFor(() => expect(opened).toHaveFocus());
    expect(window.location.search).toBe('?sec=102');
  });

  it('fills in the contact details of someone whose sign-in is found after the page opens', async () => {
    window.history.replaceState(null, '', '/code?sec=101');
    const { rerender } = render(<CodeLibraryViewer standalone />);
    await sectionHeading('101');
    rerender(<CodeLibraryViewer standalone me={{ email: 'pat@example.org' }} />);
    fireEvent.click(screen.getByRole('button', { name: /accessible version of City Code Section 101/ }));
    expect(await screen.findByLabelText(/^Email/)).toHaveValue('pat@example.org');
  });

  it('leads to the document archive only for a section whose PDF is archived', async () => {
    window.history.replaceState(null, '', '/code?sec=102');
    render(<CodeLibraryViewer standalone />);
    const [link] = await screen.findAllByRole('link', { name: /PDF in the document archive/ });
    expect(link).toHaveTextContent('for Section 102');
    expect(link).toHaveAttribute('href', '/entry-12');
    await goTo('/code?sec=101');
    await sectionHeading('101');
    expect(screen.queryByRole('link', { name: /in the document archive/ })).toBeNull();
  });

  it('says the code could not be loaded, and retries', async () => {
    codeOk = false;
    render(<CodeLibraryViewer standalone />);
    expect(await screen.findByRole('alert')).toHaveTextContent('could not be loaded');
    expect(screen.queryByText(/No published code chapters/)).toBeNull();
    codeOk = true;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull());
    expect((await screen.findAllByRole('button', { name: /General/ })).length).toBeGreaterThan(0);
  });

  it('does not report a failed search as no matches', async () => {
    render(<CodeLibraryViewer standalone />);
    await screen.findAllByRole('button', { name: /General/ });
    codeOk = false;
    fireEvent.change(screen.getByLabelText('Search City Code'), { target: { value: 'fence' } });
    expect(await screen.findByRole('alert')).toHaveTextContent('search did not work');
    expect(screen.queryByText(/No code sections match/)).toBeNull();
  });
});
