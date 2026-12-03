export const SUPPORTED_TIMEZONES = [
  "Asia/Kolkata",
  "UTC",
  "America/New_York",
  "America/Los_Angeles",
  "Europe/London",
  "Europe/Berlin",
  "Asia/Singapore",
  "Asia/Tokyo",
  "Australia/Sydney",
] as const;

export function getBrowserTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

export function buildTimeZoneOptions(browserTz: string): Array<{ value: string; label: string }> {
  const ordered = Array.from(
    new Set<string>(["Asia/Kolkata", "UTC", browserTz, ...SUPPORTED_TIMEZONES]),
  );
  return ordered.map((tz) => {
    if (tz === "Asia/Kolkata") {
      return { value: tz, label: "Asia/Kolkata (IST)" };
    }
    if (tz === "UTC") {
      return { value: tz, label: "UTC" };
    }
    if (tz === browserTz) {
      return { value: tz, label: `${tz} (Browser)` };
    }
    return { value: tz, label: tz };
  });
}

interface WallParts {
  year: number;
  month: number;
  day: number;
  hour: number;
  minute: number;
  second: number;
}

function getWallPartsInZone(date: Date, timeZone: string): WallParts {
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });
  const parts = formatter.formatToParts(date);
  const lookup = (type: Intl.DateTimeFormatPartTypes): number => {
    const found = parts.find((p) => p.type === type)?.value;
    return Number(found ?? 0);
  };
  return {
    year: lookup("year"),
    month: lookup("month"),
    day: lookup("day"),
    hour: lookup("hour") % 24,
    minute: lookup("minute"),
    second: lookup("second"),
  };
}

function pad2(n: number): string {
  return String(n).padStart(2, "0");
}

function formatOffset(offsetMinutes: number): string {
  const sign = offsetMinutes >= 0 ? "+" : "-";
  const abs = Math.abs(offsetMinutes);
  const hours = Math.floor(abs / 60);
  const minutes = abs % 60;
  return `${sign}${pad2(hours)}:${pad2(minutes)}`;
}

function computeZoneOffsetMinutes(utcMs: number, timeZone: string): number {
  const parts = getWallPartsInZone(new Date(utcMs), timeZone);
  const asUtc = Date.UTC(
    parts.year,
    parts.month - 1,
    parts.day,
    parts.hour,
    parts.minute,
    parts.second,
  );
  return Math.round((asUtc - utcMs) / 60000);
}

/**
 * Convert a wall-clock datetime-local string (YYYY-MM-DDTHH:mm or HH:mm:ss)
 * in the specified IANA timeZone into an ISO 8601 string with explicit UTC offset.
 */
export function buildIsoWithOffset(localDateTimeStr: string, timeZone: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?/.exec(
    localDateTimeStr.trim(),
  );
  if (!match) {
    throw new Error(`Invalid datetime-local value: ${localDateTimeStr}`);
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const hour = Number(match[4]);
  const minute = Number(match[5]);
  const second = Number(match[6] ?? "0");

  const wallAsUtc = Date.UTC(year, month - 1, day, hour, minute, second);
  const firstOffsetMin = computeZoneOffsetMinutes(wallAsUtc, timeZone);
  const targetUtc = wallAsUtc - firstOffsetMin * 60000;
  const refinedOffsetMin = computeZoneOffsetMinutes(targetUtc, timeZone);

  return (
    `${year}-${pad2(month)}-${pad2(day)}T${pad2(hour)}:${pad2(minute)}:${pad2(second)}` +
    formatOffset(refinedOffsetMin)
  );
}

/**
 * Convert an ISO 8601 timestamp into a `YYYY-MM-DDTHH:mm` value in `timeZone`
 * suitable for `<input type="datetime-local">`.
 */
export function formatIsoToLocalInput(isoString: string, timeZone: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    throw new Error(`Invalid ISO datetime string: ${isoString}`);
  }
  const parts = getWallPartsInZone(date, timeZone);
  return `${parts.year}-${pad2(parts.month)}-${pad2(parts.day)}T${pad2(parts.hour)}:${pad2(parts.minute)}`;
}

/**
 * Format an ISO 8601 timestamp for human display in `timeZone` (24-hour HH:mm).
 */
export function formatTimeInZone(isoString: string, timeZone: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return isoString;
  }
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

/**
 * Format an ISO 8601 date+time in `timeZone` (e.g., "Dec 3, 14:00").
 */
export function formatDateTimeInZone(isoString: string, timeZone: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) {
    return isoString;
  }
  return new Intl.DateTimeFormat("en-US", {
    timeZone,
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

export function formatConflictSummary(
  conflict: { creator: string; title: string; start: string; end: string },
  timeZone: string,
): string {
  const startLabel = formatDateTimeInZone(conflict.start, timeZone);
  const endLabel = formatTimeInZone(conflict.end, timeZone);
  const who = conflict.creator || "another user";
  return `Conflicts with ${who}'s booking '${conflict.title}' from ${startLabel} to ${endLabel} (${timeZone})`;
}

export function formatSlotChipLabel(
  slot: { start: string; end: string },
  timeZone: string,
): string {
  return `${formatTimeInZone(slot.start, timeZone)} – ${formatTimeInZone(slot.end, timeZone)}`;
}

/**
 * Convert an ISO timestamp to an RFC3339-like wall-clock Date shifted so FullCalendar
 * displays the chosen IANA timezone accurately without requiring third-party TZ plugins.
 */
export function toWallDateInZone(isoString: string, timeZone: string): Date {
  const parts = getWallPartsInZone(new Date(isoString), timeZone);
  return new Date(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second);
}

export function formatLocalDateObjToInput(date: Date): string {
  return (
    `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}` +
    `T${pad2(date.getHours())}:${pad2(date.getMinutes())}`
  );
}
