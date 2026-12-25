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

export interface ModuleFeature {
  key: string;
  label: string;
  description: string;
  default: boolean;
  enabled: boolean;
}

/** A module as `/api/modules/admin` sends it (api/app/registry_routes.py). */
export interface AdminModule {
  id: string;
  name: string;
  description: string;
  enabled: boolean;
  permissions: { key: string; label: string }[];
  features: ModuleFeature[];
}

export interface ModulePreset {
  id: string;
  label: string;
  description: string;
  enabled_modules: string[];
}
