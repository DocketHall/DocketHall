/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { Suspense } from 'react';
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import ModuleListCard from '../../core/myAccount/ModuleListCard.jsx';
import ModulePage from '../home/ModulePage.jsx';
import { buildVisibleTabs, categoryOf, isPublicTabAllowed, parsePublicLocation, publicPath } from '../home/tabs.js';

const PAGE = {
  id: 'garden_plots', label: 'Garden Plots', description: 'Look after a plot.', action_label: 'See the Gardens', category: 'city_info',
};

afterEach(cleanup);

describe('the cards on the home page', () => {
  const ALL = [
    'agendas', 'permits', 'codification', 'records', 'complaints', 'calendar', 'reservations', 'communications', 'gallery',
    'utilities', 'citations', 'ai_assistant', 'garden_plots',
  ];
  const ids = (...args) => buildVisibleTabs(...args).map((t) => t.id);

  it('come from the modules that are on, in one order', () => {
    expect(ids(ALL, new Set(), { ai_assistant: { public_front_page: true } }, [PAGE])).toEqual([
      'agendas', 'permits', 'codification', 'records', 'complaints', 'calendar', 'reserve', 'notices', 'blog', 'gallery',
      'directory', 'fees', 'forms', 'pages', 'garden_plots', 'utilities', 'citations', 'assistant',
    ]);
    expect(ids(['permits'], new Set(), {})).toEqual(['permits']);
    expect(ids(ALL, new Set(['reservations', 'blog']), {})).not.toEqual(expect.arrayContaining(['reserve']));
  });

  it('name only what is switched on', () => {
    const [notices] = buildVisibleTabs(['communications'], new Set(), { communications: { bids: false } });
    expect(notices).toMatchObject({ label: 'News, Notices & Jobs', actionLabel: 'View Notices →' });
    expect(ids(['communications'], new Set(), { communications: { blog: false } })).not.toContain('blog');
  });
});

describe('a page supplied by a module', () => {
  it('has a card while the module is on and the card is not hidden', () => {
    const [card] = buildVisibleTabs(['garden_plots'], new Set(), {}, [PAGE]);
    expect(card).toMatchObject({ id: 'garden_plots', label: 'Garden Plots', actionLabel: 'See the Gardens →' });
    expect(categoryOf(card)).toBe('city_info');
    expect(buildVisibleTabs(['garden_plots'], new Set(['garden_plots']), {}, [PAGE])).toEqual([]);
  });

  it('lives under /services/, and the app\'s own pages stay where they are', () => {
    expect(publicPath('garden_plots', 'rose lane')).toBe('/services/garden_plots/rose%20lane');
    expect(parsePublicLocation('/services/garden_plots/rose%20lane', '')).toEqual({ tab: 'garden_plots', slug: 'rose lane', fromHash: false });
    expect(isPublicTabAllowed('garden_plots', ['garden_plots'])).toBe(true);
    expect(isPublicTabAllowed('garden_plots', [])).toBe(false);
    expect(publicPath('permits')).toBe('/permits');
    expect(publicPath('overview')).toBe('/');
  });

  it('is drawn from the module\'s folder', () => {
    const pages = { garden_plots: ({ slug }) => <p>Garden {slug}</p> };
    render(<Suspense><ModulePage id="garden_plots" pages={pages} slug="rose" /></Suspense>);
    expect(screen.getByText('Garden rose')).toBeInTheDocument();
    expect(render(<ModulePage id="permits" pages={pages} />).container).toBeEmptyDOMElement();
  });
});

describe('a list supplied by a module on My Account', () => {
  it('links each thing to its page, never to an unsafe address', () => {
    const items = [
      { title: 'Rose Lane', detail: 'Until October', status: 'active', href: '/services/garden_plots' },
      { title: 'Bad', detail: '', status: '', href: 'javascript:alert(1)' },
    ];
    render(<ModuleListCard list={{ id: 'garden_plots', label: 'Garden Plots', items }} />);
    expect(screen.getByRole('heading', { name: 'Garden Plots (2)' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Rose Lane' })).toHaveAttribute('href', '/services/garden_plots');
    expect(screen.queryByRole('link', { name: 'Bad' })).toBeNull();
  });
});
