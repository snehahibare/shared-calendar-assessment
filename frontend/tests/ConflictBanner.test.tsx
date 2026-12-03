import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";

import { ConflictBanner } from "@/components/ConflictBanner";

describe("ConflictBanner", () => {
  it("renders nothing when there are no conflicts", () => {
    const { container } = render(
      <ConflictBanner
        conflicts={[]}
        suggestions={[]}
        timeZone="Asia/Kolkata"
        onSelectSlot={jest.fn()}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("lists each conflict and invokes onSelectSlot when a suggestion chip is clicked", () => {
    const onSelectSlot = jest.fn();

    render(
      <ConflictBanner
        conflicts={[
          {
            id: "evt-1",
            creator: "connectwithsne@gmail.com",
            title: "Design Sync",
            start: "2026-12-03T14:00:00+05:30",
            end: "2026-12-03T15:00:00+05:30",
          },
          {
            id: "evt-2",
            creator: "snehibare@gmail.com",
            title: "Sprint Review",
            start: "2026-12-03T15:00:00+05:30",
            end: "2026-12-03T15:30:00+05:30",
          },
        ]}
        suggestions={[
          { start: "2026-12-03T15:30:00+05:30", end: "2026-12-03T16:30:00+05:30" },
          { start: "2026-12-03T16:30:00+05:30", end: "2026-12-03T17:30:00+05:30" },
        ]}
        timeZone="Asia/Kolkata"
        onSelectSlot={onSelectSlot}
      />,
    );

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Scheduling conflict detected");
    expect(alert).toHaveTextContent(
      "Conflicts with connectwithsne@gmail.com's booking 'Design Sync' from Dec 3, 14:00 to 15:00 (Asia/Kolkata)",
    );
    expect(alert).toHaveTextContent(
      "Conflicts with snehibare@gmail.com's booking 'Sprint Review' from Dec 3, 15:00 to 15:30 (Asia/Kolkata)",
    );

    const firstChip = screen.getByRole("button", { name: "15:30 – 16:30" });
    const secondChip = screen.getByRole("button", { name: "16:30 – 17:30" });
    expect(firstChip).toBeInTheDocument();
    expect(secondChip).toBeInTheDocument();

    fireEvent.click(firstChip);
    expect(onSelectSlot).toHaveBeenCalledTimes(1);
    expect(onSelectSlot).toHaveBeenCalledWith({
      start: "2026-12-03T15:30:00+05:30",
      end: "2026-12-03T16:30:00+05:30",
    });
  });

  it("shows a fallback message when no suggestions are returned", () => {
    render(
      <ConflictBanner
        conflicts={[
          {
            id: "evt-1",
            creator: "connectwithsne@gmail.com",
            title: "All Day",
            start: "2026-12-03T09:00:00+05:30",
            end: "2026-12-03T18:00:00+05:30",
          },
        ]}
        suggestions={[]}
        timeZone="Asia/Kolkata"
        onSelectSlot={jest.fn()}
      />,
    );

    expect(
      screen.getByText(
        "No free 15-minute aligned slots are available within working hours on this day.",
      ),
    ).toBeInTheDocument();
  });
});
