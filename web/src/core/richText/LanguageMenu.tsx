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

import React from 'react';
import Popover from '../Popover.jsx';
import type { ToolProps } from '../componentTypes.js';
import { LANGUAGES } from '../richTextA11y.js';

export default function LanguageMenu({ toolProps, onPick }: { toolProps: ToolProps; onPick: (code: string) => void }) {
  return (
    <Popover
      name="Choose the language of the selected text"
      // Against the whole toolbar, so that it stays on the screen of a phone.
      around=""
      className="popover from-left"
      button={{ className: 'btn sm', ...toolProps, title: 'Mark text in another language', 'aria-label': 'Language of selected text' }}
      label={<>Lang<span aria-hidden="true">{' ▾'}</span></>}
    >
      {(close) => LANGUAGES.map(([code, name]) => (
        <button key={code} type="button" className="menu-item" onClick={() => { close(); onPick(code); }}>{name}</button>
      ))}
    </Popover>
  );
}
