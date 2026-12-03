"use client";

import React from "react";

import type { ConflictItem, SlotSuggestion } from "@/lib/api";
import { formatConflictSummary, formatSlotChipLabel } from "@/lib/datetime";

interface ConflictBannerProps {
  conflicts: ConflictItem[];
  suggestions: SlotSuggestion[];
  timeZone: string;
  onSelectSlot: (slot: SlotSuggestion) => void;
  disabled?: boolean;
}

export function ConflictBanner({
  conflicts,
  suggestions,
  timeZone,
  onSelectSlot,
  disabled = false,
}: ConflictBannerProps) {
  if (conflicts.length === 0) {
    return null;
  }

  return (
    <div
      role="alert"
      className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-900"
    >
      <div className="flex items-start gap-2.5">
        <svg
          className="mt-0.5 h-5 w-5 shrink-0 text-red-600"
          viewBox="0 0 20 20"
          fill="currentColor"
          aria-hidden="true"
        >
          <path
            fillRule="evenodd"
            d="M10 18a8 8 0 100-16 8 8 0 000 16zm-.75-11.25a.75.75 0 011.5 0v4.5a.75.75 0 01-1.5 0v-4.5zm.75 8a1 1 0 100-2 1 1 0 000 2z"
            clipRule="evenodd"
          />
        </svg>
        <div className="flex-1 space-y-2">
          <p className="font-semibold text-red-900">Scheduling conflict detected</p>
          <ul className="list-disc space-y-1 pl-4 text-red-800">
            {conflicts.map((conflict, index) => (
              <li key={conflict.id ?? `${conflict.start}-${index}`}>
                {formatConflictSummary(conflict, timeZone)}
              </li>
            ))}
          </ul>

          <div className="pt-2">
            {suggestions.length > 0 ? (
              <div className="space-y-2">
                <p className="text-xs font-medium uppercase tracking-wide text-red-800">
                  Suggested free slots ({timeZone}) — click to book
                </p>
                <div className="flex flex-wrap gap-2">
                  {suggestions.map((slot) => (
                    <button
                      key={`${slot.start}-${slot.end}`}
                      type="button"
                      disabled={disabled}
                      onClick={() => onSelectSlot(slot)}
                      className="inline-flex items-center rounded-full border border-red-300 bg-white px-3 py-1.5 text-xs font-semibold text-red-800 shadow-sm transition hover:border-red-400 hover:bg-red-100 focus:outline-none focus:ring-2 focus:ring-red-500 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {formatSlotChipLabel(slot, timeZone)}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-xs text-red-800">
                No free 15-minute aligned slots are available within working hours on this day.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
