// Copyright 2026 Ryan Hankins
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as
// published by the Free Software Foundation, either version 3 of the
// License, or (at your option) any later version.

// The most statements the server puts in one PDF.
const PER_FILE = 200;

/** The PDFs that together hold every statement of a batch, each named by the statements in it. */
export default function statementParts(url: string, count: number) {
  if (!url || !(count > PER_FILE)) return [{ href: url || '#', range: '' }];
  return Array.from({ length: Math.ceil(count / PER_FILE) }, (_, part) => ({
    href: `${url}?limit=${PER_FILE}&offset=${part * PER_FILE}`,
    range: `${part * PER_FILE + 1} to ${Math.min(count, (part + 1) * PER_FILE)}`,
  }));
}
