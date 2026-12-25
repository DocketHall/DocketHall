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


import { useState } from 'react';

/**
 * Counts the presses of Record Payment, so that the fee form starts on a payment rather than on a new fee.
 * The count is forgotten on leaving the fee tab.
 */
export function usePaymentAsked(tab: string, setTab: (tab: string) => void) {
  const [paymentAsked, setPaymentAsked] = useState(0);
  if (tab !== 'fees' && paymentAsked) setPaymentAsked(0);
  const askPayment = () => {
    setPaymentAsked((n) => n + 1);
    setTab('fees');
  };
  return { paymentAsked, askPayment };
}
