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

import React, { type Ref } from 'react';
import { useWatch } from 'react-hook-form';
import Form from '../../../core/Form.jsx';
import type { AppForm } from '../../../core/form.js';
import BusyButton from '../../../core/BusyButton.jsx';

interface PromptFormProps {
  configured: boolean;
  inputRef: Ref<HTMLInputElement>;
  form: AppForm<{ prompt: string }>;
  busy: boolean;
}

export default function PromptForm({ configured, inputRef, form, busy }: PromptFormProps) {
  const prompt = useWatch({ control: form.control, name: 'prompt' });
  return (
  <Form of={form} className="icon-row box-pad-sm">
    <input
      ref={inputRef}
      type="text"
      aria-label="AI Admin Command"
      placeholder={configured ? 'Type a command…' : 'Configure Gemini key in Email & Integrations…'}
      value={prompt}
      maxLength={2000}
      disabled={!configured}
      readOnly={busy}
      onChange={(e) => form.set('prompt', e.target.value)}
      className="grow small-text flush-top flush-bottom"
    />
    <BusyButton type="submit" className="btn sm primary" busy={!configured || busy || !prompt.trim()}>
      Send
    </BusyButton>
  </Form>
  );
}
