/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { createContext, useContext } from 'react';
import { withModulesOff } from './siteParts.js';
import type { ModuleStatusPayload } from './types.js';

export type Features = Record<string, Record<string, boolean>>;

/** Module sub-feature switches, as { moduleId: { featureKey: boolean } }. */
export const FeaturesContext = createContext<Features>({});

/** A switch nobody has told us about is on, as on the server. */
export function isFeatureOn(features: Features | null | undefined, moduleId: string, key: string) {
  return features?.[moduleId]?.[key] !== false;
}

/** The switches in the `modules` list of GET /api/modules. */
export function featuresFromModules(modules: Pick<ModuleStatusPayload, 'id' | 'enabled_features'>[] | null | undefined): Features {
  const features = Object.fromEntries((modules || []).map((m) => [m.id, m.enabled_features || {}]));
  return modules?.length ? withModulesOff(features, Object.keys(features)) : features;
}

export function useFeature(moduleId: string, key: string) {
  return isFeatureOn(useContext(FeaturesContext), moduleId, key);
}

/** Whether a module is on, for a page that links to one of another module. */
export function useModuleOn(moduleId: string) {
  return moduleId in useContext(FeaturesContext);
}
