import React, { useState } from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import BusyButton from '../BusyButton.jsx';
import CoreShell from '../CoreShell.jsx';
import AiAssistantBar from '../AiAssistantBar.jsx';
import ActionItemsPage from '../ActionItemsPage.jsx';
import FormError from '../FormError.jsx';
import { resolveNavMeta } from '../routeMeta.js';
import { ToastProvider } from '../toast.jsx';
import { ApiError } from '../api.js';

const mockApi = vi.fn();
const mockApiFetch = vi.fn();
vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  apiFetch: (...args) => mockApiFetch(...args),
}));

afterEach(() => {
  mockApi.mockReset();
  mockApiFetch.mockReset();
  history.replaceState(null, '', '/');
});

const menu = (section_title, sections) => ({
  section_title,
  items: sections.map(([section, label]) => ({ section, label })),
});
const STAFF = [['agendas', 'Manage Agendas'], ['agendas/queue', 'Submission Backlog'], ['permits-review', 'Permit Review Queue']];
const MEMBER = [['finalized-agendas', 'Finalized Agendas'], ['council', 'Propose Agenda Item'], ['permits-apply', 'Apply for Permit'],
  ['my-permits', 'My Permits'], ['complaints-file', 'File a Complaint'], ['my-complaints', 'My Complaints'],
  ['complaints-log', 'Complaint Log Book'], ['my-account/contractor', 'Contractor Registration']];

describe('STAFF-05 route names', () => {
  const toMenu = (rows) => [{ id: 'm', name: 'M', items: rows.map(([section, label]) => ({ section, label })) }];
  const menus = [...toMenu(STAFF), ...toMenu(MEMBER)];

  it('gives every route a title of its own, whichever menu view is showing', () => {
    const routes = [...STAFF, ...MEMBER].map(([section]) => section)
      .concat(['users', 'modules', 'integrations', 'audit', 'sla-rules', 'pdf-accessibility', 'preferences-general',
        'preferences-backup', 'billing', 'action-items', 'my-account', 'help', 'something-new']);
    const titles = routes.map((routePath) => resolveNavMeta({
      routePath, activeSection: routePath === 'agendas/queue' ? 'agendas' : routePath.replace('/contractor', ''), menus,
    })?.itemLabel);
    expect(titles.every(Boolean)).toBe(true);
    expect(new Set(titles).size).toBe(routes.length);
  });

  it('titles a member route opened from the staff view and announces the change', async () => {
    mockApi.mockImplementation((path) => {
      if (path === '/api/me') return Promise.resolve({ id: 1, username: 'clerk', role: 'admin', permissions: ['*'] });
      if (path === '/api/modules') {
        return Promise.resolve({ modules: [{ id: 'agendas', name: 'Agendas', nav_groups: [menu('Staff', STAFF), menu('Member', MEMBER)] }] });
      }
      if (path === '/api/branding') return Promise.resolve({ city_title: 'Springfield' });
      return Promise.resolve([]);
    });
    history.replaceState(null, '', '/app/action-items');
    render(<ToastProvider><CoreShell /></ToastProvider>);
    await waitFor(() => expect(document.title).toBe('Action Items — Springfield - DocketHall'));
    act(() => {
      history.pushState(null, '', '/app/my-account/contractor');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await waitFor(() => expect(document.title).toContain('Contractor Registration — Springfield - DocketHall'));
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Navigated to Contractor Registration'));
    expect(document.activeElement).toBe(document.getElementById('main-content'));
  });
});

describe('STAFF-02 buttons keep focus', () => {
  it('ignores presses while busy without dropping focus', () => {
    const onClick = vi.fn();
    render(<BusyButton busy onClick={onClick}>Refresh</BusyButton>);
    const button = screen.getByRole('button', { name: 'Refresh' });
    button.focus();
    fireEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
    expect(button).not.toBeDisabled();
    expect(button).toHaveAttribute('aria-disabled', 'true');
    expect(document.activeElement).toBe(button);
  });

  it('moves focus to the next row when the pressed row is removed', async () => {
    const items = [1, 2].map((n) => ({ key: `k${n}`, title: `Item ${n}`, category: 'a', badge: 'B', route: '#x' }));
    mockApi.mockImplementation((path) => Promise.resolve(path === '/api/notifications/pending' ? { items } : {}));
    render(<ToastProvider><ActionItemsPage me={{ id: 1 }} /></ToastProvider>);
    const first = await screen.findByRole('button', { name: 'Resolve Item 1' });
    first.focus();
    fireEvent.click(first);
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Resolve Item 2' })));
  });
});

describe('STAFF-13 assistant', () => {
  it('keeps focus in the input while busy and labels who is speaking', async () => {
    mockApi.mockResolvedValue({ configured: true });
    let finish;
    mockApiFetch.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    render(<ToastProvider><AiAssistantBar /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Open Staff Assistant' }));
    const input = screen.getByRole('textbox', { name: 'AI Admin Command' });
    // Opening moves focus to the window controls on the next frame.
    await waitFor(() => expect(document.activeElement).toHaveAccessibleName('Minimize Staff Assistant window'));
    input.focus();
    fireEvent.change(input, { target: { value: 'hello' } });
    fireEvent.submit(input.closest('form'));
    expect(input).not.toBeDisabled();
    expect(input).toHaveAttribute('readonly');
    expect(document.activeElement).toBe(input);
    expect(screen.getByText('You said:')).toHaveClass('sr-only');
    await act(async () => { finish({ ok: false, status: 500, json: async () => null }); });
    expect(document.activeElement).toBe(input);
  });
});

describe('STAFF-06 field errors', () => {
  it('marks and focuses the field the server named', async () => {
    function Form() {
      const [error, setError] = useState(null);
      return (
        <form onSubmit={(e) => {
          e.preventDefault();
          setError(new ApiError('Email is not valid', 422, [{ loc: ['body', 'email'], msg: 'bad' }]));
        }}
        >
          <FormError error={error} fields={{ email: 'f-email' }} />
          <label htmlFor="f-email">Email</label>
          <input id="f-email" />
          <button type="submit">Save</button>
        </form>
      );
    }
    render(<Form />);
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    const input = screen.getByRole('textbox');
    await waitFor(() => expect(input).toHaveAttribute('aria-invalid', 'true'));
    expect(document.activeElement).toBe(input);
    expect(within(input.closest('form')).getByRole('alert')).toHaveTextContent('Email is not valid');
  });
});
