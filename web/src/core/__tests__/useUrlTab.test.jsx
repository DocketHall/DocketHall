/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { APP_NAVIGATED_EVENT, pushAppUrl, useUrlItemId, useUrlTab } from '../useUrlTab.js';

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

  it('keeps the chosen tab when validTabs is a fresh array on each render', () => {
    function InlineTabsHarness() {
      const tabs = [...TABS];
      const [tab, setTab] = useUrlTab('records-repo', tabs, tabs[0], 'repository');
      return (
        <div>
          <span data-testid="active-tab">{tab}</span>
          {tabs.map((t) => (
            <button key={t} type="button" onClick={() => setTab(t)}>
              {t}
            </button>
          ))}
        </div>
      );
    }
    render(<InlineTabsHarness />);
    expect(screen.getByTestId('active-tab').textContent).toBe('repository');

    fireEvent.click(screen.getByRole('button', { name: 'add' }));
    expect(screen.getByTestId('active-tab').textContent).toBe('add');
    expect(window.location.pathname).toBe('/app/records-repo/add');
  });

  it('supports skipUrl when switching tab for an item-level URL', () => {
    window.history.replaceState(null, '', '/app/records-repo/42');
    function SkipHarness() {
      const [tab, setTab] = useUrlTab('records-repo', TABS, 'repository', '');
      return (
        <div>
          <span data-testid="tab">{tab}</span>
          <button type="button" onClick={() => setTab('add', { skipUrl: true })}>skip</button>
        </div>
      );
    }
    render(<SkipHarness />);
    fireEvent.click(screen.getByRole('button', { name: 'skip' }));
    expect(screen.getByTestId('tab').textContent).toBe('add');
    expect(window.location.pathname).toBe('/app/records-repo/42');
  });
});

describe('useUrlItemId', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/app/permits-review');
  });

  function ItemHarness({ initialId = null }) {
    const [selectedId, setSelectedId] = useUrlItemId('permits-review', initialId);
    return (
      <div>
        <span data-testid="selected-id">{selectedId ?? 'none'}</span>
        <button type="button" onClick={() => setSelectedId(17)}>open-17</button>
        <button type="button" onClick={() => setSelectedId(null)}>close</button>
      </div>
    );
  }

  it('initializes from URL /app/<section>/<id> and updates URL on select/close', () => {
    window.history.replaceState(null, '', '/app/permits-review/42');
    render(<ItemHarness />);
    expect(screen.getByTestId('selected-id').textContent).toBe('42');

    fireEvent.click(screen.getByRole('button', { name: 'close' }));
    expect(screen.getByTestId('selected-id').textContent).toBe('none');
    expect(window.location.pathname).toBe('/app/permits-review');

    fireEvent.click(screen.getByRole('button', { name: 'open-17' }));
    expect(screen.getByTestId('selected-id').textContent).toBe('17');
    expect(window.location.pathname).toBe('/app/permits-review/17');
  });

  it('syncs selectedId on browser popstate', () => {
    render(<ItemHarness />);
    fireEvent.click(screen.getByRole('button', { name: 'open-17' }));
    expect(window.location.pathname).toBe('/app/permits-review/17');

    act(() => {
      window.history.replaceState(null, '', '/app/permits-review');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    expect(screen.getByTestId('selected-id').textContent).toBe('none');
  });
});

describe('pushAppUrl', () => {
  it('pushAppUrl announces the change', () => {
    const seen = vi.fn();
    window.addEventListener(APP_NAVIGATED_EVENT, seen);
    pushAppUrl('/app/citations-manage/ledger');
    expect(location.pathname).toBe('/app/citations-manage/ledger');
    expect(seen).toHaveBeenCalledTimes(1);
    window.removeEventListener(APP_NAVIGATED_EVENT, seen);
  });
});
