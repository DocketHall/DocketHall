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

import { useCallback, useState } from 'react';
import { useViewFocus } from '../../core/useViewFocus.js';

/** Which step the buyer went to, and what there is to tell them about it. */
export function useReservationSteps() {
  // 'form' or 'check' when the buyer chose to go there; '' follows from the order.
  const [chosenStep, setChosenStep] = useState('');
  const [error, setError] = useState<unknown>(null); // about the form on screen
  const [problem, setProblem] = useState(''); // about the reservation as a whole
  const [linkNote, setLinkNote] = useState('');

  // Each move to another step puts the focus on its heading. Opening the page does not.
  const [moves, setMoves] = useState(0);
  const heading = useViewFocus(moves || '');

  const goTo = useCallback((next: string) => {
    setChosenStep(next);
    setError(null);
    setProblem('');
    setLinkNote('');
    setMoves((n) => n + 1);
  }, []);

  return { chosenStep, error, setError, problem, setProblem, linkNote, setLinkNote, heading, goTo };
}
