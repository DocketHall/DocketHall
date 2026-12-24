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
import BusyButton from '../../../core/BusyButton.jsx';

export default function PromptForm({ configured, inputRef, prompt, setPrompt, busy, onSubmit }) {
  return (
  <form
    onSubmit={onSubmit}
    className="u-display-flex u-gap-45 u-p-p6rem-p75rem u-border-top-1px-solid-slate-200 u-bg-white"
  >
    <input
      ref={inputRef}
      type="text"
      aria-label="AI Admin Command"
      placeholder={configured ? 'Type a command…' : 'Configure Gemini key in Email & Integrations…'}
      value={prompt}
      maxLength={2000}
      disabled={!configured}
      readOnly={busy}
      onChange={(e) => setPrompt(e.target.value)}
      className="u-grow u-minw-0"
    />
    <BusyButton type="submit" className="btn sm primary" busy={!configured || busy || !prompt.trim()}>
      Send
    </BusyButton>
  </form>
  );
}
