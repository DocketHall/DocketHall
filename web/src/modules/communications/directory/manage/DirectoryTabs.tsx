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

import { handleTabListKeyDown } from '../../../../core/a11y.js';
import type { DirectoryVm } from './useDirectoryEditors.js';

export default function DirectoryTabs({ vm }: { vm: DirectoryVm }) {
  const { tab, setTab, contacts, resourcesOn, resources, boards, locations, faqs } = vm;
  return (
    <div className="tabs" role="tablist" aria-label="Directory management sections" onKeyDown={handleTabListKeyDown}>
      <button role="tab" aria-selected={tab === 'contacts'} tabIndex={tab === 'contacts' ? 0 : -1} type="button" className={`btn sm${tab === 'contacts' ? ' active' : ''}`} onClick={() => setTab('contacts')}>
        Staff &amp; Council ({contacts.length})
      </button>
      {resourcesOn && (
        <button role="tab" aria-selected={tab === 'resources'} tabIndex={tab === 'resources' ? 0 : -1} type="button" className={`btn sm${tab === 'resources' ? ' active' : ''}`} onClick={() => setTab('resources')}>
          Local Business &amp; Resources ({resources.length})
        </button>
      )}
      <button role="tab" aria-selected={tab === 'boards'} tabIndex={tab === 'boards' ? 0 : -1} type="button" className={`btn sm${tab === 'boards' ? ' active' : ''}`} onClick={() => setTab('boards')}>
        Boards &amp; Commissions ({boards.length})
      </button>
      <button role="tab" aria-selected={tab === 'locations'} tabIndex={tab === 'locations' ? 0 : -1} type="button" className={`btn sm${tab === 'locations' ? ' active' : ''}`} onClick={() => setTab('locations')}>
        Locations &amp; Parks ({locations.length})
      </button>
      <button role="tab" aria-selected={tab === 'faqs'} tabIndex={tab === 'faqs' ? 0 : -1} type="button" className={`btn sm${tab === 'faqs' ? ' active' : ''}`} onClick={() => setTab('faqs')}>
        Self-Service FAQs ({faqs.length})
      </button>
    </div>
  );
}
