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

import type { MouseEvent, ReactNode } from 'react';
import { downloadSpreadsheet } from './downloads.js';
import { useToast } from './toast.jsx';

/** Every download of a spreadsheet. It says when the file is not complete and when the export fails. */
export default function CsvLink({ href, className, children }: { href: string; className?: string; children: ReactNode }) {
  const showToast = useToast();

  function download(e: MouseEvent) {
    e.preventDefault();
    void downloadSpreadsheet(href, showToast);
  }

  return <a className={className} href={href} download onClick={download}>{children}</a>;
}
