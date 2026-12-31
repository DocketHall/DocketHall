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

import type { DirectoryData } from './useDirectoryData.js';
import TabList from '../../../../core/TabList.jsx';

interface DirectoryTabsProps {
  tab: string;
  setTab: (tab: string) => void;
  resourcesOn: boolean;
  lists: DirectoryData;
}

export default function DirectoryTabs({ tab, setTab, resourcesOn, lists }: DirectoryTabsProps) {
  const { contacts, resources, boards, locations, faqs } = lists;
  return (
    <TabList
      label="Directory management sections"
      tab={tab}
      onTab={setTab}
      tabs={[
        ['contacts', `Staff & Council (${contacts.length})`],
        resourcesOn && ['resources', `Local Business & Resources (${resources.length})`],
        ['boards', `Boards & Commissions (${boards.length})`],
        ['locations', `Locations & Parks (${locations.length})`],
        ['faqs', `Self-Service FAQs (${faqs.length})`],
      ]}
    />
  );
}
