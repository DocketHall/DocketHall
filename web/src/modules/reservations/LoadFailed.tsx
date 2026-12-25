/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';

export default function LoadFailed({ what, source }: { what: string; source: { error: string; load: () => void } }) {
  if (!source.error) return null;
  return (
    <div role="alert" className="error-msg">
      {what} could not be loaded: {source.error}{' '}
      <button type="button" className="btn sm" onClick={source.load}>Try Again</button>
    </div>
  );
}
