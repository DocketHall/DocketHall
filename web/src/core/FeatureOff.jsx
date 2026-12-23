/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';

/** Shown at the address of a staff page whose module switch is off. */
export default function FeatureOff({ isAdmin = false, onNavigate }) {
  return (
    <div className="card">
      <h1 className="u-margin-top-0">This feature is turned off</h1>
      <p>An administrator can turn it on under Manage Modules.</p>
      {isAdmin && (
        <button type="button" className="btn primary" onClick={() => onNavigate('#modules')}>
          Open Manage Modules
        </button>
      )}
    </div>
  );
}
