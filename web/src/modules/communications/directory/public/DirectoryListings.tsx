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

import React from 'react';
import EmptyState from '../../../../core/EmptyState.jsx';
import { ContactSections, ResourceSection, LocationSection, BoardSection, FaqSection, type FaqGroup } from './DirectorySections.jsx';
import type { Faq, PublicDirectory } from '../../types.js';

function groupByCategory(faqs: Faq[]) {
  const faqGroups: FaqGroup[] = [];
  const groupMap = new Map<string, FaqGroup>();
  for (const fq of faqs) {
    const cat = fq.category || 'General';
    if (!groupMap.has(cat)) {
      const g = { category: cat, items: [] };
      groupMap.set(cat, g);
      faqGroups.push(g);
    }
    groupMap.get(cat)!.items // set just above if it was missing
     .push(fq);
  }
  return faqGroups;
}

interface DirectoryListingsProps {
  data: PublicDirectory;
  /** Whether these are the matches of a search. */
  searched: boolean;
  features: Record<string, boolean>;
  subTab: string;
  resourceCat: string;
  setResourceCat: (category: string) => void;
}

export default function DirectoryListings({ data, searched, features, subTab, resourceCat, setResourceCat }: DirectoryListingsProps) {
  const elected = data.contacts.filter((c) => c.is_elected);
  const staff = data.contacts.filter((c) => !c.is_elected);
  const resourceCategories = Array.from(new Set(data.resources.map((r) => r.category).filter(Boolean)));
  const faqGroups = groupByCategory(data.faqs);
  const shows = (section: string) => subTab === 'all' || subTab === section;

  const found = (['contacts', 'resources', 'locations', 'boards', 'faqs'] as const).some((part) => shows(part) && data[part].length > 0);

  return (
    <div className="stack-lg">
      {shows('contacts') && <ContactSections elected={elected} staff={staff} />}
      {features.resources !== false && shows('resources') && (
        <ResourceSection resources={data.resources} categories={resourceCategories} resourceCat={resourceCat} setResourceCat={setResourceCat} />
      )}
      {shows('locations') && <LocationSection locations={data.locations} />}
      {shows('boards') && <BoardSection boards={data.boards} />}
      {shows('faqs') && <FaqSection groups={faqGroups} />}

      {/* The resources of a category that has none say so themselves. */}
      {!found && !(resourceCat && shows('resources')) && (
        <EmptyState>{searched ? 'No directory entries match your search.' : 'Nothing is published here yet.'}</EmptyState>
      )}
    </div>
  );
}
