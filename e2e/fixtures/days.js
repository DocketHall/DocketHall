/** The date that many days from today, so that a sample does not become a thing of the past. */
export const day = (offset) => new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);
