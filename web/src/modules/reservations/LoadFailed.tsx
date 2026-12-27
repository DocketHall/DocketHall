/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import LoadError from '../../core/LoadError.jsx';

export default function LoadFailed({ what, source }: { what: string; source: { error: string; load: () => void } }) {
  if (!source.error) return null;
  return (
    <LoadError what={what} message={source.error} onRetry={source.load} />
  );
}
