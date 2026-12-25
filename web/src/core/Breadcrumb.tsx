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
import type { CSSProperties, MouseEventHandler, ReactNode } from 'react';

interface BreadcrumbProps {
  items?: Array<{ label: ReactNode; href?: string; onClick?: MouseEventHandler; text?: boolean }>;
  className?: string;
  style?: CSSProperties;
}

/**
 * Accessible breadcrumb navigation using the shared .page-breadcrumb styling.
 */
export default function Breadcrumb({ items = [], className = '', style }: BreadcrumbProps) {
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
                  onClick={item.onClick}
                >
                  {item.label}
                </button>
              ) : (
                <a
                  href={item.href || '/'}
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
