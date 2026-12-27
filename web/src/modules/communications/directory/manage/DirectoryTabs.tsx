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

import type { DirectoryVm } from './useDirectoryEditors.js';
import TabList from '../../../../core/TabList.jsx';

export default function DirectoryTabs({ vm }: { vm: DirectoryVm }) {
  const { tab, setTab, contacts, resourcesOn, resources, boards, locations, faqs } = vm;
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
