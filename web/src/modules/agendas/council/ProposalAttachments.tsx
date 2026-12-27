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

import React, { useRef, useState } from 'react';
import Tag from '../../../core/Tag.jsx';
import { formatSize } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import FileInput from '../../../core/FileInput.jsx';
import type { Dispatch, SetStateAction } from 'react';
import { useSizeCheck } from '../../../core/uploadKinds.js';

interface ProposalAttachmentsProps {
  queuedFiles: File[];
  setQueuedFiles: Dispatch<SetStateAction<File[]>>;
}

/** Files to send with the proposal, chosen or dropped, and removable until then. */
export default function ProposalAttachments({ queuedFiles, setQueuedFiles }: ProposalAttachmentsProps) {
  const [dropActive, setDropActive] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const withinSize = useSizeCheck('agenda_file');
  return (
    <div className="field gap-below">
      <label id="cs-files-label" htmlFor="cs-files">Attachments (optional)</label>
      <div
        id="cs-drop-zone"
        className={`drop-zone${dropActive ? ' file-drag-over' : ''}`}
        role="button"
        tabIndex={0}
        aria-labelledby="cs-files-label cs-drop-zone"
        onClick={() => fileInputRef.current?.click()}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInputRef.current?.click(); } }}
        onDragOver={(e) => { e.preventDefault(); setDropActive(true); }}
        onDragLeave={() => setDropActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDropActive(false);
          const files = withinSize(e.dataTransfer?.files);
          if (files.length) setQueuedFiles(prev => [...prev, ...files]);
        }}
      >
        Drag &amp; drop files here, or click to select attachments
      </div>
      <FileInput
        id="cs-files"
        ref={fileInputRef}
        kind="agenda_file"
        multiple
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const files = Array.from(e.target.files || []);
          if (files.length) setQueuedFiles(prev => [...prev, ...files]);
          e.target.value = '';
        }}
      />
      {queuedFiles.length > 0 && (
        <div id="cs-file-list" className="cluster gap-above-sm">
          {queuedFiles.map((f, idx) => (
            <Tag key={`${f.name}-${idx}`} className="icon-label">
              <span>{f.name} ({formatSize(f.size)})</span>
              <button
                type="button"
                aria-label={`Remove ${f.name}`}
                className="icon-button"
                data-focus-group="queued-file"
                onClick={(e) => {
                  const restore = holdFocus(e.currentTarget);
                  setQueuedFiles(prev => prev.filter((_, i) => i !== idx));
                  restore();
                }}
              >
                &times;
              </button>
            </Tag>
          ))}
        </div>
      )}
    </div>
  );
}
