import {
  buildIsoWithOffset,
  buildTimeZoneOptions,
  formatConflictSummary,
  formatIsoToLocalInput,
  formatSlotChipLabel,
  toWallDateInZone,
} from "@/lib/datetime";

describe("datetime timezone helpers", () => {
  it("builds ISO 8601 strings with explicit +05:30 offset for Asia/Kolkata", () => {
    expect(buildIsoWithOffset("2026-12-03T14:00", "Asia/Kolkata")).toBe(
      "2026-12-03T14:00:00+05:30",
    );
  });

  it("builds ISO 8601 strings with +00:00 offset for UTC", () => {
    expect(buildIsoWithOffset("2026-12-03T08:30", "UTC")).toBe("2026-12-03T08:30:00+00:00");
  });

  it("handles DST offsets accurately in America/New_York", () => {
    // July is EDT (-04:00), December is EST (-05:00)
    expect(buildIsoWithOffset("2026-07-15T10:00", "America/New_York")).toBe(
      "2026-07-15T10:00:00-04:00",
    );
    expect(buildIsoWithOffset("2026-12-03T10:00", "America/New_York")).toBe(
      "2026-12-03T10:00:00-05:00",
    );
  });

  it("converts UTC ISO timestamps to datetime-local values in the chosen timezone", () => {
    // 08:30 UTC == 14:00 IST
    expect(formatIsoToLocalInput("2026-12-03T08:30:00Z", "Asia/Kolkata")).toBe(
      "2026-12-03T14:00",
    );
    expect(formatIsoToLocalInput("2026-12-03T08:30:00Z", "UTC")).toBe("2026-12-03T08:30");
  });

  it("formats conflict summary and slot chip labels in target timezone", () => {
    const summary = formatConflictSummary(
      {
        creator: "connectwithsne@gmail.com",
        title: "Design Sync",
        start: "2026-12-03T08:30:00Z",
        end: "2026-12-03T09:30:00Z",
      },
      "Asia/Kolkata",
    );
    expect(summary).toBe(
      "Conflicts with connectwithsne@gmail.com's booking 'Design Sync' from Dec 3, 14:00 to 15:00 (Asia/Kolkata)",
    );

    const chip = formatSlotChipLabel(
      { start: "2026-12-03T09:30:00Z", end: "2026-12-03T10:30:00Z" },
      "Asia/Kolkata",
    );
    expect(chip).toBe("15:00 – 16:00");
  });

  it("projects ISO instants into wall-clock Date objects for FullCalendar", () => {
    const wall = toWallDateInZone("2026-12-03T08:30:00Z", "Asia/Kolkata");
    expect(wall.getFullYear()).toBe(2026);
    expect(wall.getMonth()).toBe(11);
    expect(wall.getDate()).toBe(3);
    expect(wall.getHours()).toBe(14);
    expect(wall.getMinutes()).toBe(0);
  });

  it("includes IST, UTC, and deduplicated browser timezone in options", () => {
    const opts = buildTimeZoneOptions("America/Chicago");
    expect(opts[0]).toEqual({ value: "Asia/Kolkata", label: "Asia/Kolkata (IST)" });
    expect(opts[1]).toEqual({ value: "UTC", label: "UTC" });
    expect(opts[2]).toEqual({ value: "America/Chicago", label: "America/Chicago (Browser)" });
  });
});
