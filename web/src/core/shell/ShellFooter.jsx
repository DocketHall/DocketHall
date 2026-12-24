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
      className="u-mt-200 u-border-top-1px-solid-slate-200 u-bg-white u-p-p85rem-1p25rem"
    >
      <div
        className="u-maxw-var-cd-container-max-1200px u-m-0-auto u-display-flex u-items-center u-justify-center"
      >
        <PoweredByDocketHall />
      </div>
    </footer>
  );
}
