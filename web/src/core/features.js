/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { createContext, useContext } from 'react';

/** Module sub-feature switches, as { moduleId: { featureKey: boolean } }. */
export const FeaturesContext = createContext({});

/** A switch nobody has told us about is on, as on the server. */
export function isFeatureOn(features, moduleId, key) {
  return features?.[moduleId]?.[key] !== false;
}

/** The switches in the `modules` list of GET /api/modules. */
export function featuresFromModules(modules) {
  return Object.fromEntries((modules || []).map((m) => [m.id, m.enabled_features || {}]));
}

export function useFeature(moduleId, key) {
  return isFeatureOn(useContext(FeaturesContext), moduleId, key);
}
