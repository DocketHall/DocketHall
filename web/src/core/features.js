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

export const RESERVATIONS_OFF = { reservations: false, programs: false, spot_reservations: false };

/**
 * The switches in the `modules` list of GET /api/modules. The calendar page is shared with
 * Reservations, so a module of the pair that is missing from the list is turned off here.
 */
export function featuresFromModules(modules) {
  const features = Object.fromEntries((modules || []).map((m) => [m.id, m.enabled_features || {}]));
  if (modules?.length) {
    if (!features.reservations) features.reservations = RESERVATIONS_OFF;
    if (!features.calendar) features.calendar = { events: false };
  }
  return features;
}

export function useFeature(moduleId, key) {
  return isFeatureOn(useContext(FeaturesContext), moduleId, key);
}
