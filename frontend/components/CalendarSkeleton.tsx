import React from "react";

export function CalendarSkeleton() {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <div className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-indigo-600/20" />
            <div className="space-y-1.5">
              <div className="h-4 w-32 animate-pulse rounded bg-slate-200" />
              <div className="h-3 w-40 animate-pulse rounded bg-slate-100" />
            </div>
          </div>
          <div className="h-8 w-24 animate-pulse rounded-lg bg-slate-200" />
        </div>
      </div>

      <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6">
        <div className="mb-4 h-16 animate-pulse rounded-2xl border border-slate-200 bg-white p-4 shadow-sm" />
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="space-y-3" aria-label="Loading calendar">
            <div className="h-8 w-1/3 animate-pulse rounded-md bg-slate-200" />
            <div className="grid grid-cols-7 gap-2">
              {Array.from({ length: 7 }).map((_, i) => (
                <div key={i} className="h-96 animate-pulse rounded-lg bg-slate-100" />
              ))}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
