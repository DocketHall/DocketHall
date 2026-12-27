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

import React, { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import TabList from '../TabList.jsx';
import { tabPanelAttrs } from '../a11y.js';

const TABS = [['one', 'Bills'], false, ['two', <>Fees <b>2</b></>], null, ['three', 'Late']];

function Page() {
  const [tab, setTab] = useState('one');
  return (
    <>
      <TabList label="Money" prefix="money" className="flush" tab={tab} onTab={setTab} tabs={TABS} />
      <div {...tabPanelAttrs('money', tab)}>{tab}</div>
    </>
  );
}

describe('TabList', () => {
  it('has one selected tab, which names its panel', () => {
    render(<Page />);
    expect(screen.getByRole('tablist', { name: 'Money' })).toHaveClass('tabs', 'flush');
    expect(screen.getAllByRole('tab').map((t) => [t.textContent, t.tabIndex, t.getAttribute('aria-selected')]))
      .toEqual([['Bills', 0, 'true'], ['Fees 2', -1, 'false'], ['Late', -1, 'false']]);
    fireEvent.click(screen.getByRole('tab', { name: 'Fees 2' }));
    expect(screen.getByRole('tabpanel', { name: 'Fees 2' })).toHaveTextContent('two');
    expect(screen.getByRole('tab', { name: 'Fees 2' })).toHaveClass('active');
    expect(screen.getByRole('tab', { selected: true })).toHaveAttribute('aria-controls', 'money-tabpanel');
  });

  it('opens the next, last and first tab with the arrow keys, End and Home', () => {
    render(<Page />);
    screen.getByRole('tab', { name: 'Bills' }).focus();
    for (const [key, opened] of [['ArrowRight', 'two'], ['End', 'three'], ['ArrowRight', 'one'], ['ArrowLeft', 'three'], ['Home', 'one'], ['a', 'one']]) {
      fireEvent.keyDown(document.activeElement, { key });
      expect(screen.getByRole('tabpanel')).toHaveTextContent(opened);
      expect(screen.getByRole('tab', { selected: true })).toHaveFocus();
    }
  });
});
