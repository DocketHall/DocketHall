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
 * Consistent empty-state callout using the shared .empty-state CSS primitive.
 *
 * @param {{ icon?: import('react').ReactNode, title?: import('react').ReactNode, description?: import('react').ReactNode, action?: import('react').ReactNode,
 *   className?: string, style?: import('react').CSSProperties, role?: string, children?: import('react').ReactNode }} props
 */
export default function EmptyState({ icon, title, description, action, className = '', style, role, children }) {
  return (
    <div className={`empty-state${className ? ` ${className}` : ''}`} style={style} role={role}>
      {children && <p className="empty-state-desc">{children}</p>}
      {icon && (
        <div aria-hidden="true" style={{ marginBottom: '.5rem', display: 'flex', justifyContent: 'center' }}>
          {icon}
        </div>
      )}
      {title && <p className="empty-state-title">{title}</p>}
      {description && <p className="empty-state-desc">{description}</p>}
      {action && <div style={{ marginTop: '.5rem' }}>{action}</div>}
    </div>
  );
}
