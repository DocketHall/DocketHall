/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { useUrlTab } from '../useUrlTab.js';

const TABS = ['repository', 'foia', 'add', 'notifications'];

function TabHarness({ initialTab = '' }) {
  const [tab, setTab] = useUrlTab('records-repo', TABS, 'repository', initialTab);
  return (
    <div>
      <span data-testid="active-tab">{tab}</span>
      {TABS.map((t) => (
        <button key={t} type="button" onClick={() => setTab(t)}>
          {t}
        </button>
      ))}
    </div>
  );
}

describe('useUrlTab', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/app/records-repo');
  });

  it('initializes from URL path segment when present', () => {
    window.history.replaceState(null, '', '/app/records-repo/foia');
    render(<TabHarness />);
    expect(screen.getByTestId('active-tab').textContent).toBe('foia');
  });

  it('pushes /app/<section>/<tab> on tab change and /app/<section> for default tab', () => {
    render(<TabHarness />);
    expect(screen.getByTestId('active-tab').textContent).toBe('repository');

    fireEvent.click(screen.getByRole('button', { name: 'add' }));
    expect(screen.getByTestId('active-tab').textContent).toBe('add');
    expect(window.location.pathname).toBe('/app/records-repo/add');

    fireEvent.click(screen.getByRole('button', { name: 'repository' }));
    expect(screen.getByTestId('active-tab').textContent).toBe('repository');
    expect(window.location.pathname).toBe('/app/records-repo');
  });

  it('updates active tab on browser popstate', () => {
    render(<TabHarness />);
    fireEvent.click(screen.getByRole('button', { name: 'foia' }));
    expect(window.location.pathname).toBe('/app/records-repo/foia');

    act(() => {
      window.history.replaceState(null, '', '/app/records-repo/notifications');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    expect(screen.getByTestId('active-tab').textContent).toBe('notifications');
  });
});
