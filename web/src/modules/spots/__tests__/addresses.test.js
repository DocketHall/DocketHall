/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { expect, it } from 'vitest';
import calendarModule from '../../calendar/index.jsx';
import { movedAddress, resolveRoute } from '../../../core/shell/resolveRoute.js';
import spotsModule from '../index.jsx';

it('opens each view, also from links in emails sent when it was a calendar tab', () => {
  const routes = [...calendarModule.routes, ...spotsModule.routes];
  const page = (path) => resolveRoute(path, routes, { permissions: ['*'] })?.component;
  expect(page('spots/maps')).toBe(page('spots'));
  expect(page('calendar-manage/programs')).not.toBe(page('spots'));
  expect(movedAddress('calendar-manage/spots', routes)).toBe('spots');
});
