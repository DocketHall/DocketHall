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

/* Search box, severity chips and category chips on the Action Items page. */

import React from 'react';
import type { Ref } from 'react';
import { isUrgent } from './actionItems.js';
import { CATEGORY_LABELS } from './actionItemsUtils.js';
import type { ActionItem } from './componentTypes.js';
import FilterChips from './FilterChips.jsx';
import { rowsFor } from './filterChoices.js';
import type { FilterChoice } from './filterChoices.js';

const SEVERITIES: FilterChoice<ActionItem>[] = [
  { id: 'all', label: 'All Severities' },
  { id: 'urgent', label: 'Urgent', test: isUrgent },
  { id: 'standard', label: 'Standard', test: (it) => !isUrgent(it) },
];

export const categoryName = (it: ActionItem) => CATEGORY_LABELS[it.category] || it.category;

/** The categories that the items have, as the page and the header filter by them. */
export function categoryChoices(items: ActionItem[], all: string): FilterChoice<ActionItem>[] {
  const first = new Map(items.map((it) => [it.category, it]));
  return [
    { id: 'all', label: all },
    ...[...first.values()].map((it) => ({ id: it.category, label: categoryName(it), test: (other: ActionItem) => other.category === it.category })),
  ];
}

export const NO_FILTER = { search: '', severity: 'all', category: 'all' };

function hasText(it: ActionItem, search: string) {
  const q = search.trim().toLowerCase();
  return !q || [it.title, it.detail, it.badge, categoryName(it)].some((text) => String(text || '').toLowerCase().includes(q));
}

/** The items each filter leaves for the others, and those that all of them leave. */
export function filterItems(items: ActionItem[], { search, severity, category }: typeof NO_FILTER) {
  const categories = categoryChoices(items, 'All Categories');
  const found = items.filter((it) => hasText(it, search));
  const forSeverity = rowsFor(found, categories, category);
  return { categories, forSeverity, forCategory: rowsFor(found, SEVERITIES, severity), shown: rowsFor(forSeverity, SEVERITIES, severity) };
}

export default function ActionItemsFilters({ items, filters, onChange, searchRef }: {
  items: ActionItem[];
  filters: typeof NO_FILTER;
  onChange: (filters: typeof NO_FILTER) => void;
  searchRef?: Ref<HTMLInputElement>;
}) {
  const { categories, forSeverity, forCategory } = filterItems(items, filters);
  return (
    <div className="stack surface box-pad gap-below">
      <div className="between gap-lg">
        <input
          ref={searchRef}
          type="search"
          aria-label="Filter action items"
          placeholder="Search action items…"
          value={filters.search}
          onChange={(e) => onChange({ ...filters, search: e.target.value })}
          className="field-lg"
        />
        <FilterChips label="Severity" choices={SEVERITIES} rows={forSeverity} value={filters.severity} onChange={(severity) => onChange({ ...filters, severity })} />
      </div>
      {categories.length > 2 && (
        <FilterChips label="Category" choices={categories} rows={forCategory} value={filters.category} onChange={(category) => onChange({ ...filters, category })} />
      )}
    </div>
  );
}
