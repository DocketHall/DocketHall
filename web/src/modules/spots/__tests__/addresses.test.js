/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { describe, expect, it } from 'vitest';
import calendarModule from '../../calendar/index.jsx';
import spotsModule from '../index.jsx';

const open = (module, hash) => module.routes.map((r) => r.match(hash)).find(Boolean) || null;

describe('staff addresses', () => {
  it('opens each view, also from links in emails sent when it was a calendar tab', () => {
    expect(open(spotsModule, 'spots')).toEqual({ initialTab: '' });
    expect(open(spotsModule, 'spots/maps')).toEqual({ initialTab: 'maps' });
    expect(open(spotsModule, 'calendar-manage/spots')).toEqual({ initialTab: '' });
    expect(open(calendarModule, 'calendar-manage/spots')).toBeNull();
    expect(open(calendarModule, 'calendar-manage/programs')).toEqual({ initialTab: 'programs' });
  });
});
