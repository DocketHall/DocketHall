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
import ServiceIcon from '../../../core/ServiceIcon.jsx';

interface AssistantLauncherProps {
  buttonRef: Ref<HTMLButtonElement>;
  messageCount: number;
  onOpen: () => void;
}

export default function AssistantLauncher({ buttonRef, messageCount, onOpen }: AssistantLauncherProps) {
  return (
  <button
    ref={buttonRef}
    type="button"
    className="btn sm staff-assistant-btn"
    aria-haspopup="dialog"
    aria-expanded={false}
    aria-label="Open Staff Assistant"
    onClick={onOpen}
  >
    <ServiceIcon id="assistant" size={15} inheritColor />
    <span className="hdr-label">Staff Assistant{messageCount > 0 ? ` (${messageCount})` : ''}</span>
  </button>
  );
}
