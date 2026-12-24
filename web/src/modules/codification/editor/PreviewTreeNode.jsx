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

/** @param {{ node: any, path: number[], onUpdateNode: Function, onFlattenChildren: Function, onRemoveChild?: Function }} props */
export function PreviewTreeNode({
  node,
  path,
  onUpdateNode,
  onFlattenChildren,
  onRemoveChild,
}) {
  const children = node.children || [];
  return (
    <div style={{ borderLeft: path.length > 2 ? '2px solid var(--cd-slate-300)' : 'none', paddingLeft: path.length > 2 ? '.65rem' : 0, marginTop: '.3rem' }}>
      <div className="cluster-center small-text">
        <input
          aria-label="Preview section number"
          className="cod-compact-control cod-level"
          value={node.section_number}
          onChange={(e) => onUpdateNode(path, 'section_number', e.target.value)}
        />
        <input
          aria-label="Preview section title"
          className="cod-compact-control field-md"
          value={node.title}
          onChange={(e) => onUpdateNode(path, 'title', e.target.value)}
        />
        <span className="muted small-text">
          {children.length > 0 ? `${children.length} sub-sections` : `${node.subsection_count || 0} inline subs`}
          {node.ordinance_ref ? ` · ${node.ordinance_ref}` : ''}
        </span>
        {children.length > 0 && (
          <button type="button" className="btn sm" onClick={() => onFlattenChildren(path)}>
            Flatten into 1 Doc
          </button>
        )}
        {onRemoveChild && path.length > 2 && (
          <button type="button" className="btn sm danger" aria-label={`Remove subsection ${path.join('.')}`} onClick={() => onRemoveChild(path)}>
            Remove
          </button>
        )}
      </div>
      {node.body_preview && !children.length && (
        <pre className="cod-snapshot cod-node-text">
          {node.body_preview}
        </pre>
      )}
      {children.length > 0 && (
        <div className="gap-above-sm flush-bottom">
          {children.map((child, idx) => (
            <PreviewTreeNode
              key={idx}
              node={child}
              path={[...path, idx]}
              onUpdateNode={onUpdateNode}
              onFlattenChildren={onFlattenChildren}
              onRemoveChild={onRemoveChild}
            />
          ))}
        </div>
      )}
    </div>
  );
}
