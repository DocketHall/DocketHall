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

/**
 * Accessible breadcrumb navigation using the shared .page-breadcrumb styling.
 *
 * @param {{
 *   items?: Array<{ label: import('react').ReactNode, href?: string, onClick?: import('react').MouseEventHandler, text?: boolean }>,
 *   className?: string,
 *   style?: import('react').CSSProperties,
 * }} props
 */
export default function Breadcrumb({ items = [], className = '', style }) {
  if (!items.length) return null;
  return (
    <nav
      aria-label="Breadcrumb"
      className={`page-breadcrumb${className ? ` ${className}` : ''}`}
      style={style}
    >
      <ol className="page-breadcrumb-trail">
        {items.map((item, idx) => {
          const isLast = idx === items.length - 1;
          return (
            <li key={`${item.label}-${idx}`}>
              {idx > 0 && <span aria-hidden="true">/</span>}
              {isLast ? (
                <span className="page-breadcrumb-current" aria-current="page">
                  {item.label}
                </span>
              ) : item.text ? (
                <span>{item.label}</span>
              ) : item.onClick ? (
                <button
                  type="button"
                  className="link-btn"
                  style={{ fontSize: '.8rem', fontWeight: 500, padding: 0, minHeight: 24 }}
                  onClick={item.onClick}
                >
                  {item.label}
                </button>
              ) : (
                <a
                  href={item.href || '/'}
                  style={{ color: 'var(--cd-primary)', fontWeight: 500, textDecoration: 'none' }}
                >
                  {item.label}
                </a>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
