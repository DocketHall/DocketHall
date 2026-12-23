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
import { PoweredByDocketHall } from '../PublicChrome.jsx';

export default function ShellFooter() {
  return (
    <footer
      style={{
        marginTop: '2rem',
        borderTop: '1px solid var(--cd-slate-200)',
        background: 'var(--cd-white)',
        padding: '.85rem 1.25rem',
      }}
    >
      <div
        style={{
          maxWidth: 'var(--cd-container-max, 1200px)',
          margin: '0 auto',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <PoweredByDocketHall />
      </div>
    </footer>
  );
}
