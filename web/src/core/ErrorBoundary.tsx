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
import type { ReactNode } from 'react';
import { isMissingPart } from './siteUpdated.js';

interface ErrorBoundaryProps {
  children?: ReactNode;
  /**
   * Shown in place of a part that could not be loaded, so that the rest of the page, and what
   * was typed there, stays. Any other error goes on to the boundary around the page.
   */
  fallback?: ReactNode;
  /** Around an extra that the page can do without, such as a floating button: after any error it is left out. */
  optional?: boolean;
  /** The address of what is inside. When it changes, a failure is over: the next page gets its own try. */
  address?: string;
}

const reload = () => window.location.reload();

/** In place of one part of a form or page, when an update has replaced the file it is in. */
export function PartMissing() {
  return (
    <div role="alert" className="form-error">
      The site was updated, so this part cannot be shown. Copy anything you have not saved, then reload the page.{' '}
      <button type="button" className="btn sm" onClick={reload}>Reload page</button>
    </div>
  );
}

export default class ErrorBoundary extends React.Component<ErrorBoundaryProps, { failed: boolean; error: unknown }> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { failed: false, error: null };
  }

  static getDerivedStateFromError(error: unknown) {
    return { failed: true, error };
  }

  componentDidUpdate(before: ErrorBoundaryProps) {
    if (this.state.failed && before.address !== this.props.address) this.setState({ failed: false, error: null });
  }

  componentDidCatch(error: unknown) {
    console.error('Unhandled UI error:', error);
  }

  render() {
    const { failed, error } = this.state;
    if (!failed) return this.props.children;
    if (this.props.optional) return null;
    const updated = isMissingPart(error);
    if (this.props.fallback !== undefined) {
      if (updated) return this.props.fallback;
      throw error;
    }
    return (
      <div role="alert" className="card column-narrow">
        <h1 className="large-text">{updated ? 'The site was updated' : 'Something went wrong'}</h1>
        <p>
          {updated
            ? 'This page is from before the update. Reload it to go on. If that does not help, check your connection.'
            : (error as Error | null)?.message || 'Unexpected rendering error'}
        </p>
        <button type="button" className="btn primary" onClick={reload}>
          Reload page
        </button>
      </div>
    );
  }
}
