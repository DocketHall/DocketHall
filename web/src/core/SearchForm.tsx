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
import type { FormEvent, ReactNode } from 'react';

interface SearchFormProps {
  label: string;
  resultsId?: string;
  className?: string;
  children: ReactNode;
}

/**
 * A search box with a button to press. The results follow the typing, but a phone's keyboard covers them and nothing
 * else says that they are there: the button puts the keyboard away and brings them into view.
 */
export default function SearchForm({ label, resultsId, className = 'icon-row', children }: SearchFormProps) {
  const show = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    // Off the box, so that the keyboard goes away, but not nowhere: Tab must go on from here.
    e.currentTarget.querySelector<HTMLButtonElement>('button[type=submit]')?.focus({ preventScroll: true });
    if (resultsId) document.getElementById(resultsId)?.scrollIntoView?.({ block: 'start' });
  };
  return (
    <form role="search" aria-label={label} className={className} onSubmit={show}>
      {children}
      <button type="submit" className="btn sm primary">Search</button>
    </form>
  );
}
