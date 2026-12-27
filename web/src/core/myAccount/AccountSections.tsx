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
import type { AccountData, AccountPart, AccountUser, LinkedPart, Navigate } from '../componentTypes.js';
import AccountBillsCard from './AccountBillsCard.jsx';
import FormsAndAlertsCard from './FormsAndAlertsCard.jsx';
import ModuleListCard from './ModuleListCard.jsx';
import ServicesCard from './ServicesCard.jsx';

/** The lists under the tabs; "All Activity" shows every one the city has turned on. */
interface AccountSectionsProps {
  tab: string;
  user: AccountUser;
  data: AccountData;
  parts: AccountPart[];
  onNavigate: Navigate;
}

export default function AccountSections({ tab, user, data, parts, onNavigate }: AccountSectionsProps) {
  const linked = parts.filter((part): part is LinkedPart => Boolean(part.links));
  return (
    <>
      {tab === 'all' && linked.length > 0 && <ServicesCard parts={linked} data={data} onNavigate={onNavigate} />}

      {parts.map(({ moduleId, tab: own }) => own && (tab === 'all' || tab === own.id) && (
        <own.Card key={moduleId} user={user} items={(data[own.list] || []) as never[] /* the module's card knows its rows */} />
      ))}

      {(tab === 'all' || tab === 'bills') && <AccountBillsCard user={user} bills={data.bills || []} enabledModules={data.enabled_modules} />}

      {(tab === 'all' || tab === 'forms') && <FormsAndAlertsCard user={user} parts={parts} data={data} />}

      {tab === 'all' && (data.module_lists || []).map((list) => list.items.length > 0 && <ModuleListCard key={list.id} list={list} />)}
    </>
  );
}
