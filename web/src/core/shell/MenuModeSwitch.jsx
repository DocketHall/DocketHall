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

function Mode({ mode, label, uiMode, setUiMode }) {
  return (
    <button
      type="button"
      onClick={() => setUiMode(mode)}
      aria-pressed={uiMode === mode}
      style={{
        margin: 0,
        width: 'auto',
        padding: '.3rem .5rem',
        minHeight: 24,
        fontSize: '.74rem',
        fontWeight: uiMode === mode ? 700 : 500,
        borderRadius: '5px',
        border: 'none',
        background: uiMode === mode ? 'var(--c-slate-900)' : 'transparent',
        color: uiMode === mode ? 'var(--c-white)' : 'var(--c-slate-600)',
        cursor: 'pointer',
      }}
    >
      {label}
    </button>
  );
}

export default function MenuModeSwitch({ uiMode, setUiMode }) {
  return (
    <div
      className="u-display-flex u-align-items-center u-justify-content-space-between u-gap-0p4rem u-margin-bottom-0p55rem u-padding-0p25rem-0p4rem u-background-slate-50 u-border-1px-solid-slate-200 u-border-radius-8px u-font-size-0p76rem"
    >
      <div role="group" aria-label="Admin menu mode" className="u-display-inline-flex u-gap-0p2rem">
        <Mode mode="simple" label="Simple" uiMode={uiMode} setUiMode={setUiMode} />
        <Mode mode="full" label="Full" uiMode={uiMode} setUiMode={setUiMode} />
      </div>
    </div>
  );
}
