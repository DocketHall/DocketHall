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

import React, { type FormEventHandler, type Ref } from 'react';
import BusyButton from '../../../core/BusyButton.jsx';

interface PromptFormProps {
  configured: boolean;
  inputRef: Ref<HTMLInputElement>;
  prompt: string;
  setPrompt: (prompt: string) => void;
  busy: boolean;
  onSubmit: FormEventHandler<HTMLFormElement>;
}

export default function PromptForm({ configured, inputRef, prompt, setPrompt, busy, onSubmit }: PromptFormProps) {
  return (
  <form
    onSubmit={onSubmit}
    className="icon-row box-pad-sm"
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
      className="grow small-text flush-top flush-bottom"
    />
    <BusyButton type="submit" className="btn sm primary" busy={!configured || busy || !prompt.trim()}>
      Send
    </BusyButton>
  </form>
  );
}
