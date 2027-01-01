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

/**
 * Testing Library, with every component shown inside the router, as on the site. vitest.config.js puts this in
 * the place of `@testing-library/react`. `at` is the address the page is opened with; every test starts at `/`:
 *
 *   render(page, { at: '/app/records-repo/7' });
 */
import React, { createContext, Fragment, use } from 'react';
import { createBrowserRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { afterEach } from 'vitest';
import LeaveGuard from '../core/LeaveGuard.jsx';
import * as library from '../../node_modules/@testing-library/react/dist/@testing-library/react.esm.js';

export * from '../../node_modules/@testing-library/react/dist/@testing-library/react.esm.js';

const Shown = createContext(null);
const Page = () => <><LeaveGuard />{use(Shown)}</>;

let router = null;

function routerHere() {
  const { pathname, search, hash } = window.location;
  const here = `${pathname}${search}${hash}`;
  if (!router) router = createBrowserRouter([{ path: '*', element: <Page /> }]);
  const at = router.state.location;
  if (`${at.pathname}${at.search}${at.hash}` !== here) void router.navigate(here, { replace: true });
  return router;
}

function inRouter(wrapper) {
  const Inner = wrapper || Fragment;
  const site = routerHere();
  return function Site({ children }) {
    return <Shown value={<Inner>{children}</Inner>}><RouterProvider router={site} useTransitions={false} /></Shown>;
  };
}

export function render(ui, { at, ...options } = {}) {
  if (at) window.history.replaceState(null, '', at);
  return library.render(ui, { ...options, wrapper: inRouter(options.wrapper) });
}

export const renderHook = (hook, options = {}) => library.renderHook(hook, { ...options, wrapper: inRouter(options.wrapper) });

/** Follow a link to `to`, as the person would. */
export const goTo = (to, options) => library.act(() => { void routerHere().navigate(to, options); });

/** Press Back. */
export const goBack = () => library.act(() => new Promise((resolve) => {
  window.addEventListener('popstate', () => resolve(), { once: true });
  window.history.back();
}));

export function cleanup() {
  library.cleanup();
  router?.dispose();
  router = null;
  window.history.replaceState(null, '', '/');
}
afterEach(cleanup);
