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
import { act, fireEvent, goBack, goTo, render, screen } from '@testing-library/react';
import { useNavigate } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../api.js';
import { ToastProvider, useToast } from '../toast.jsx';

describe('ToastProvider', () => {
  function ToastHarness() {
    const showToast = useToast();
    return (
      <div>
        <button type="button" onClick={() => showToast('Saved cleanly', 'ok')}>Trigger Ok</button>
        <button type="button" onClick={() => showToast('Request failed', 'error')}>Trigger Error</button>
      </div>
    );
  }

  it('ToastProvider exposes assertive alert for errors, polite status for ok, and explicit dismiss', () => {
    render(
      <ToastProvider>
        <ToastHarness />
      </ToastProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Trigger Ok' }));
    expect(screen.getByRole('status')).toHaveTextContent('Saved cleanly');

    fireEvent.click(screen.getByRole('button', { name: 'Trigger Error' }));
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Request failed');

    const dismissButtons = screen.getAllByRole('button', { name: 'Dismiss notification' });
    fireEvent.click(dismissButtons[0]);
    expect(screen.queryByText('Saved cleanly')).not.toBeInTheDocument();
  });
});

describe('unhandled API failures', () => {
  it('are shown to the user', async () => {
    render(<ToastProvider><p>page</p></ToastProvider>);
    const event = new Event('unhandledrejection', { cancelable: true });
    event.reason = new ApiError('Section number already exists', 409);
    act(() => { window.dispatchEvent(event); });
    expect(await screen.findByRole('alert')).toHaveTextContent('Section number already exists');
    expect(event.defaultPrevented).toBe(true);
  });
});

describe('an error message', () => {
  function Harness() {
    const showToast = useToast();
    const navigate = useNavigate();
    return (
      <div>
        <button type="button" onClick={() => showToast('Request failed', 'error')}>Fail</button>
        <button type="button" onClick={() => showToast('Saved', 'ok')}>Succeed</button>
        <button type="button" onClick={() => { showToast('One file refused', 'error'); showToast('One file saved', 'ok'); }}>Partly</button>
        <button type="button" onClick={() => showToast('Working on it')}>Answer</button>
        <button type="button" onClick={() => showToast('Uploaded, but hard to read', 'warning')}>Warn</button>
        <button type="button" role="tab" aria-selected="false">Next tab</button>
        <form onSubmit={(e) => e.preventDefault()}><button type="submit">Try again</button></form>
        <button type="button" onClick={() => navigate('/app/elsewhere')}>Leave</button>
        <button type="button" onClick={() => { showToast('Saved, but not sent', 'error'); navigate('/app/record'); }}>Fail and open</button>
      </div>
    );
  }
  const press = (name) => fireEvent.click(screen.getByText(name));
  const start = () => render(<ToastProvider><Harness /></ToastProvider>);
  afterEach(() => window.history.replaceState(null, '', '/'));

  it.each(['Succeed', 'Leave', 'Answer', 'Next tab', 'Try again'])('goes once a later action is done: %s', (next) => {
    start();
    press('Fail');
    expect(screen.getByRole('alert')).toHaveTextContent('Request failed');
    press(next);
    expect(screen.queryByText('Request failed')).not.toBeInTheDocument();
  });

  it('is not how a warning about something that worked looks, and the warning stays too', () => {
    vi.useFakeTimers();
    try {
      start();
      press('Warn');
      act(() => { vi.advanceTimersByTime(60_000); });
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      const warning = screen.getByText('Uploaded, but hard to read').closest('.toast');
      expect(warning).toHaveClass('warning');
      press('Succeed');
      expect(warning).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it('goes when the browser goes back', async () => {
    window.history.pushState(null, '', '/app/elsewhere');
    start();
    press('Fail');
    await goBack();
    expect(screen.queryByText('Request failed')).not.toBeInTheDocument();
  });

  it('goes when a link to another part of the page is followed', () => {
    start();
    press('Fail');
    fireEvent.click(document.body);
    goTo('#section-2');
    expect(screen.queryByText('Request failed')).not.toBeInTheDocument();
  });

  it.each([['Partly', 'One file refused'], ['Fail and open', 'Saved, but not sent']])(
    'stays when the same action goes on: %s', (action, text) => {
      start();
      press(action);
      expect(screen.getByRole('alert')).toHaveTextContent(text);
    },
  );
});
