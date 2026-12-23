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
      className="u-margin-top-2rem u-border-top-1px-solid-slate-200 u-background-white u-padding-0p85rem-1p25rem"
    >
      <div
        className="u-max-width-container-max u-margin-0-auto u-display-flex u-align-items-center u-justify-content-center"
      >
        <PoweredByDocketHall />
      </div>
    </footer>
  );
}
