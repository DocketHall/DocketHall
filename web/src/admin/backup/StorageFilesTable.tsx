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
import DataTable from '../../core/DataTable.jsx';
import { formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import { formatBytes, FileStatus } from './storageFiles.jsx';
import type { StorageItem } from './types.js';

interface StorageFilesTableProps {
  items: StorageItem[];
  deletingKey: string;
  handleDelete: (item: StorageItem) => void;
}

export default function StorageFilesTable({ items, deletingKey, handleDelete }: StorageFilesTableProps) {
  return (
    <div role="region" aria-label="Storage files" tabIndex={0} className="scroll-x">
      <DataTable aria-label="Storage files" className="table">
        <thead>
          <tr>
            <th scope="col">Object Key</th>
            <th scope="col">Module</th>
            <th scope="col">Size</th>
            <th scope="col">Modified</th>
            <th scope="col">Status &amp; References</th>
            <th scope="col">Action</th>
          </tr>
        </thead>
        <tbody>
          {items.map((it) => (
            <tr key={it.key}>
              <td className="code-text small-text wrap-anywhere narrow">
                {it.key}
              </td>
              <td className="nowrap small-text">{it.module}</td>
              <td className="nowrap small-text">{formatBytes(it.size_bytes)}</td>
              <td className="nowrap small-text">
                {it.last_modified ? formatDate(it.last_modified) : '—'}
              </td>
              <td className="small-text narrow">
                <div className="link-list">
                  <FileStatus status={it.status} />
                  {it.references && it.references.length > 0 ? (
                    <span className="muted small-text">
                      {it.references.join('; ')}
                    </span>
                  ) : (
                    <span className="muted small-text">
                      {it.status === 'recent'
                        ? 'Unreferenced (within grace window)'
                        : 'No database or markdown references'}
                    </span>
                  )}
                </div>
              </td>
              <td className="nowrap">
                {it.status === 'referenced' ? (
                  <span className="muted small-text" title="Delete from the source record instead">
                    In use
                  </span>
                ) : (
                  <BusyButton
                    type="button"
                    className="btn sm danger"
                    aria-label={`Delete storage object ${it.key}`}
                    busy={deletingKey === it.key}
                    onClick={() => handleDelete(it)}
                  >
                    {deletingKey === it.key ? 'Deleting…' : 'Delete'}
                  </BusyButton>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </DataTable>
    </div>
  );
}
