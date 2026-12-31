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

import type { PermitUse, ChecklistItem } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';

const BUILT_IN: ['requires_plans' | 'requires_coi' | 'requires_survey', string, string][] = [
  ['requires_plans', 'Design Plans', 'plan'],
  ['requires_coi', 'Certificate of Insurance', 'insurance'],
  ['requires_survey', 'Land Survey / Photos', 'survey'],
];

/**
 * The documents a permit item asks for, each marked done or not.
 * `categories` and `items` are the kinds of file and the checklist entries already attached.
 */
export function documentChecklist(
  use: PermitUse | null | undefined, categories: string[] = [], contractorInsured: boolean | undefined = false,
  items: (string | undefined)[] = [],
): ChecklistItem[] {
  const have = categories.join(' ').toLowerCase();
  const answered = new Set(items.filter((name): name is string => Boolean(name)).map((name) => name.toLowerCase()));
  const builtIn = BUILT_IN.filter(([key]) => use?.[key]).map(([, name, word]) => ({
    name, required: true, note: '', built_in: true,
    done: have.includes(word) || (word === 'insurance' && Boolean(contractorInsured)),
  }));
  const extra = (use?.extra_documents || []).map((d) => ({ note: '', ...d, built_in: false, done: answered.has(d.name.toLowerCase()) }));
  return [...builtIn, ...extra];
}

export function missingDocuments(
  use: PermitUse | null | undefined, categories: string[], contractorInsured: boolean | undefined, items: (string | undefined)[] = [],
) {
  return documentChecklist(use, categories, contractorInsured, items).filter((d) => d.required && !d.done).map((d) => d.name);
}

/** The required documents an application on screen still lacks, counting its saved and chosen files. */
export function formMissingDocuments(
  { draftDocs, queuedDocs, performedBy, contractorCheck }: Pick<ApplicationForm, 'draftDocs' | 'queuedDocs' | 'performedBy' | 'contractorCheck'>,
  use: PermitUse | null | undefined,
) {
  const attached = [...draftDocs, ...queuedDocs];
  return missingDocuments(
    use, attached.map((d) => d.category), performedBy === 'contractor' && contractorCheck?.contractor?.coi_on_file, attached.map((d) => d.item),
  );
}
