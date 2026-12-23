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

export default function PdfExportChecklist({ defaultOpen = false }) {
  return (
    <details className="card u-margin-bottom-0p85rem u-padding-0p6rem-0p85rem" open={defaultOpen}>
      <summary className="u-cursor-pointer u-font-weight-600 u-font-size-0p9rem">
        Before You Export: Clerk Accessible PDF Checklist
      </summary>
      <div className="u-margin-top-0p45rem u-font-size-0p84rem u-line-height-1p55">
        <ul className="u-margin-0-0-0p45rem-1p25rem">
          <li><strong>Word / Google Docs / InDesign:</strong> Use built-in Heading styles (Heading 1 → 2 → 3), real lists, and real tables with header rows (never layout tables or screenshots of tables).</li>
          <li><strong>Alt text:</strong> Add descriptive alt text to logos, seals, maps, charts, and photos.</li>
          <li><strong>Metadata:</strong> Set Document Title and Language (e.g., <code>en-US</code>) before exporting.</li>
          <li><strong>Export properly:</strong> Enable <strong>“Tagged PDF” / “Document structure tags for accessibility”</strong> — never use Print-to-PDF or scan paper when a source file exists.</li>
          <li><strong>If you cannot re-export the source:</strong> publish a human-reviewed <strong>web page</strong> and retire the PDF. Keeping the PDF public beside it is only for technical or legal limits, which you must record.</li>
        </ul>
      </div>
    </details>
  );
}
