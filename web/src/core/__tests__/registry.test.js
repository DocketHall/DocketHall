import { describe, expect, it } from 'vitest';
import { loadEnabledFrontendModules } from '../registry.js';

describe('loading the staff pages of the enabled modules', () => {
  const gardenPlots = { id: 'garden_plots', prefNavItems: [], routes: [{ match: () => ({}), component: () => null }] };
  const folders = { garden_plots: async () => ({ default: gardenPlots }) };

  it('loads a folder when the server lists a module of the same name', async () => {
    expect(await loadEnabledFrontendModules(['garden_plots', 'no_pages'], folders)).toEqual({ garden_plots: gardenPlots });
    expect(await loadEnabledFrontendModules([], folders)).toEqual({});
  });

  it('finds the folders in src/modules', async () => {
    expect((await loadEnabledFrontendModules(['gallery'])).gallery.routes).not.toHaveLength(0);
  });

  it('adds the calendar pages once, also when only reservations are on', async () => {
    expect(Object.keys(await loadEnabledFrontendModules(['reservations']))).toEqual(['calendar']);
    expect(Object.keys(await loadEnabledFrontendModules(['calendar', 'reservations']))).toEqual(['calendar']);
  });
});
