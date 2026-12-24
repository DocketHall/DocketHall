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

export default function SetupNotice({ canConfigure, onNavigate }) {
  return (
    <div
      style={{
        padding: '.6rem .75rem',
        background: 'var(--cd-amber-50)',
        borderBottom: '1px solid var(--cd-amber-200)',
        fontSize: '.8rem',
        color: 'var(--cd-amber-800)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        gap: '.5rem',
        flexWrap: 'wrap',
      }}
    >
      <span>AI API key is not configured.</span>
      {canConfigure && (
        <button
          type="button"
          className="btn sm"
          onClick={() => onNavigate?.('/app/integrations')}
          style={{ fontSize: '.74rem' }}
        >
          Email &amp; Integrations &rarr;
        </button>
      )}
    </div>
  );
}
