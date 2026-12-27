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

// What the city records happened at the city's time, wherever it is read, as on its papers and in its emails.

interface Clock { day: string; time: string }

// Until the city's settings arrive, the clock of this browser. A visitor who came before has them already.
let zone: string | undefined;

/** Use the time zone of the city, from `/api/branding`. */
export function setCityZone(name: string | null | undefined) {
  if (!name) return;
  try {
    new Intl.DateTimeFormat('en-US', { timeZone: name });
    zone = name;
  } catch {
    // This browser does not know the zone, so its own clock stays.
  }
}

/** The day and time in the city at a moment: "2027-01-06" and "18:00". */
export function cityClock(at: Date): Clock {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
    timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  }).formatToParts(at).map((part) => [part.type, part.value]));
  return { day: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` };
}

/** Today in the city, as "2027-01-06". */
export const todayIso = () => cityClock(new Date()).day;

/** The moment of a day and time in the city, such as "2027-01-06T18:00". NaN when it is not one. */
export function cityMoment(wall: string): Date {
  const wanted = Date.parse(`${wall}Z`);
  const error = (at: number) => {
    const { day, time } = cityClock(new Date(at));
    return Date.parse(`${day}T${time}Z`) - wanted;
  };
  if (Number.isNaN(wanted)) return new Date(NaN);
  const near = wanted - error(wanted);
  return new Date(near - error(near)); // the second step is for a night when the clocks change
}

/** The value of a `datetime-local` box, in the city's time, from a moment. */
export function toCityInput(iso: string | null | undefined): string {
  const at = new Date(iso || NaN);
  if (Number.isNaN(at.getTime())) return '';
  const { day, time } = cityClock(at);
  return `${day}T${time}`;
}

/** "6:00 PM" by the visitor's own clock, for a deadline that runs while they look at it. */
export const viewerTime = (at: Date) => new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit', hour12: true }).format(at).replace(/\s/g, ' ');

/** "Wednesday", for a day such as "2027-01-06". */
export const weekday = (day: string) => new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', weekday: 'long' }).format(new Date(`${day}T00:00:00Z`));
