/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { createContext, useContext } from 'react';
import { withModulesOff } from './siteParts.js';

/** Module sub-feature switches, as { moduleId: { featureKey: boolean } }. */
export const FeaturesContext = createContext({});

/** A switch nobody has told us about is on, as on the server. */
export function isFeatureOn(features, moduleId, key) {
  return features?.[moduleId]?.[key] !== false;
}

/** The switches in the `modules` list of GET /api/modules. */
export function featuresFromModules(modules) {
  const features = Object.fromEntries((modules || []).map((m) => [m.id, m.enabled_features || {}]));
  return modules?.length ? withModulesOff(features, Object.keys(features)) : features;
}

export function useFeature(moduleId, key) {
  return isFeatureOn(useContext(FeaturesContext), moduleId, key);
}
