const DAY_IN_MS = 24 * 60 * 60 * 1000;

export function parseISODate(value: string): Date | null {
  const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
  const normalized = dateOnly
    ? `${value}T00:00:00.000Z`
    : value;
  const parsed = new Date(normalized);
  if (Number.isNaN(parsed.getTime())) return null;
  if (dateOnly && parsed.toISOString().slice(0, 10) !== value) return null;
  return parsed;
}

export function toDateKey(value: string): string | null {
  const parsed = parseISODate(value);
  return parsed ? parsed.toISOString().slice(0, 10) : null;
}

export function addDays(dateKey: string, amount: number): string {
  const parsed = parseISODate(dateKey);
  if (!parsed) return dateKey;
  parsed.setUTCDate(parsed.getUTCDate() + amount);
  return parsed.toISOString().slice(0, 10);
}

export function getDateRange(startDate: string, endDate: string): string[] {
  const start = parseISODate(startDate);
  const end = parseISODate(endDate);
  if (!start || !end || start.getTime() > end.getTime()) return [];

  const dates: string[] = [];
  for (let time = start.getTime(); time <= end.getTime(); time += DAY_IN_MS) {
    dates.push(new Date(time).toISOString().slice(0, 10));
  }
  return dates;
}

export function daysBetween(earlierDate: string, laterDate: string): number | null {
  const earlier = toDateKey(earlierDate);
  const later = toDateKey(laterDate);
  if (!earlier || !later) return null;
  return (Date.parse(`${later}T00:00:00.000Z`) - Date.parse(`${earlier}T00:00:00.000Z`)) / DAY_IN_MS;
}

export function formatLongDate(dateKey: string): string {
  const parsed = parseISODate(dateKey);
  return parsed
    ? new Intl.DateTimeFormat('en-US', {
        month: 'long',
        day: 'numeric',
        year: 'numeric',
        timeZone: 'UTC',
      }).format(parsed)
    : dateKey;
}

export function formatShortDate(dateKey: string): string {
  const parsed = parseISODate(dateKey);
  return parsed
    ? new Intl.DateTimeFormat('en-US', {
        month: 'short',
        day: 'numeric',
        timeZone: 'UTC',
      }).format(parsed)
    : dateKey;
}

export function localToday(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}
