/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import ViewTabs from '../shell/ViewTabs.jsx';

describe('the Staff/Resident switch', () => {
  it.each([['my-permits', '#my-permits'], ['my-complaints', '#my-account']])('from the queue, with %s in the menu, opens %s', (section, opened) => {
    const navigate = vi.fn();
    render(<ViewTabs effectiveNavView="staff" setNavView={vi.fn()} activeSection="permits-review" memberModuleMenus={[{ id: 'm', name: 'M', items: [{ section, label: 'Mine' }] }]} hash="permits-review" navigate={navigate} />);
    fireEvent.click(screen.getByRole('tab', { name: 'Resident / Member' }));
    expect(navigate).toHaveBeenCalledWith(opened);
  });

  it.each([
    ['staff', 'End', 'member'],
    ['member', 'Home', 'staff'],
    ['staff', 'ArrowRight', 'member'],
    ['member', 'ArrowLeft', 'staff'],
  ])('from %s, %s chooses %s', (from, key, to) => {
    const setNavView = vi.fn();
    render(<ViewTabs effectiveNavView={from} setNavView={setNavView} activeSection="" memberModuleMenus={[]} hash="" navigate={vi.fn()} />);
    fireEvent.keyDown(screen.getByRole('tablist'), { key });
    expect(setNavView).toHaveBeenCalledWith(to);
    expect(screen.getByRole('tab', { name: to === 'staff' ? 'Staff / Admin' : 'Resident / Member' })).toHaveFocus();
  });
});
