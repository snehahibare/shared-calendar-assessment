"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import interactionPlugin from "@fullcalendar/interaction";
import timeGridPlugin from "@fullcalendar/timegrid";
import type { DatesSetArg, DateSelectArg, EventClickArg, EventContentArg, EventInput } from "@fullcalendar/core";
import { signIn, useSession } from "next-auth/react";

import { CalendarSkeleton } from "@/components/CalendarSkeleton";
import { EventModal, EventModalMode } from "@/components/EventModal";
import { Header } from "@/components/Header";
import { ApiError, CalendarEvent, UnauthorizedError, fetchEvents } from "@/lib/api";
import { getCreatorDisplayName, getCreatorStyle } from "@/lib/creators";
import {
  buildIsoWithOffset,
  buildTimeZoneOptions,
  formatIsoToLocalInput,
  formatLocalDateObjToInput,
  formatTimeInZone,
  getBrowserTimeZone,
  toWallDateInZone,
} from "@/lib/datetime";

interface CalendarDashboardProps {
  idToken: string;
  userName?: string | null;
  userEmail: string;
  userImage?: string | null;
  allowedEmails: string[];
  sessionError?: "RefreshTokenError";
}

interface HoveredEventInfo {
  event: CalendarEvent;
  x: number;
  y: number;
}

const POLL_INTERVAL_MS = 4000;

function getCurrentWeekWallRange(timeZone: string): { start: Date; end: Date } {
  const nowWall = toWallDateInZone(new Date().toISOString(), timeZone);
  const start = new Date(
    nowWall.getFullYear(),
    nowWall.getMonth(),
    nowWall.getDate() - nowWall.getDay(),
  );
  const end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 7);
  return { start, end };
}

function formatSyncTimeInZone(date: Date, timeZone: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone,
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

export function CalendarDashboard({
  idToken,
  userName,
  userEmail,
  userImage,
  allowedEmails,
  sessionError,
}: CalendarDashboardProps) {
  const calendarRef = useRef<FullCalendar | null>(null);
  const { data: clientSession } = useSession();

  const [mounted, setMounted] = useState<boolean>(false);
  const [browserTz, setBrowserTz] = useState<string>("UTC");
  const tzOptions = useMemo(() => buildTimeZoneOptions(browserTz), [browserTz]);

  const [selectedTz, setSelectedTz] = useState<string>("Asia/Kolkata");
  const [currentView, setCurrentView] = useState<"timeGridWeek" | "timeGridDay">("timeGridWeek");
  const [rangeTitle, setRangeTitle] = useState<string>("");
  const [visibleWallRange, setVisibleWallRange] = useState<{ start: Date; end: Date } | null>(null);

  const effectiveSessionError = clientSession?.error ?? sessionError;
  const activeIdToken =
    effectiveSessionError === "RefreshTokenError"
      ? ""
      : clientSession === null
        ? ""
        : (clientSession?.idToken ?? idToken);

  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [initialLoading, setInitialLoading] = useState<boolean>(true);
  const [isSyncing, setIsSyncing] = useState<boolean>(false);
  const [lastSyncedAt, setLastSyncedAt] = useState<Date | null>(null);
  const [authRequired, setAuthRequired] = useState<boolean>(
    effectiveSessionError === "RefreshTokenError" || !activeIdToken,
  );
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [toastError, setToastError] = useState<string | null>(null);

  const [modalMode, setModalMode] = useState<EventModalMode | null>(null);
  const [hoveredInfo, setHoveredInfo] = useState<HoveredEventInfo | null>(null);

  useEffect(() => {
    setBrowserTz(getBrowserTimeZone());
    setMounted(true);
  }, []);

  // Fallback range in case FullCalendar's datesSet did not fire on mount
  useEffect(() => {
    if (!mounted) return;
    setVisibleWallRange((prev) => prev ?? getCurrentWeekWallRange(selectedTz));
  }, [mounted, selectedTz]);

  const visibleRangeIso = useMemo(() => {
    if (!visibleWallRange) return null;
    return {
      start: buildIsoWithOffset(formatLocalDateObjToInput(visibleWallRange.start), selectedTz),
      end: buildIsoWithOffset(formatLocalDateObjToInput(visibleWallRange.end), selectedTz),
    };
  }, [visibleWallRange, selectedTz]);

  const showToast = useCallback((message: string) => {
    setToastError(message);
  }, []);

  useEffect(() => {
    if (!toastError) return;
    const timer = setTimeout(() => setToastError(null), 5000);
    return () => clearTimeout(timer);
  }, [toastError]);

  const loadEvents = useCallback(
    async (_background = false) => {
      if (!mounted || !visibleRangeIso) return;
      if (!activeIdToken || effectiveSessionError === "RefreshTokenError") {
        setAuthRequired(true);
        setFetchError("Missing or expired Google ID token. Please sign in again.");
        setInitialLoading(false);
        setIsSyncing(false);
        return;
      }

      setIsSyncing(true);

      try {
        const fetched = await fetchEvents(activeIdToken, visibleRangeIso);
        setEvents(fetched);
        setFetchError(null);
        setAuthRequired(false);
        setLastSyncedAt(new Date());
      } catch (err) {
        if (err instanceof UnauthorizedError) {
          setAuthRequired(true);
          setFetchError(err.message);
          return;
        }
        const message =
          err instanceof ApiError
            ? `Sync error (${err.status}): ${err.message}`
            : "Could not reach backend calendar API.";
        setFetchError(message);
        showToast(message);
      } finally {
        setInitialLoading(false);
        setIsSyncing(false);
      }
    },
    [mounted, visibleRangeIso, activeIdToken, effectiveSessionError, showToast],
  );

  // Fetch immediately as soon as mounted, session idToken, and visible range are ready
  useEffect(() => {
    if (!mounted) return;
    if (!activeIdToken || effectiveSessionError === "RefreshTokenError") {
      setAuthRequired(true);
      setFetchError("Missing or expired Google ID token. Please sign in again.");
      setInitialLoading(false);
      setIsSyncing(false);
      return;
    }
    setAuthRequired(false);
    if (!visibleRangeIso) return;
    void loadEvents(false);
  }, [mounted, activeIdToken, effectiveSessionError, visibleRangeIso, loadEvents]);

  // Live sync every 4 seconds, pausing when tab is hidden
  useEffect(() => {
    if (!mounted || !visibleRangeIso || authRequired || !activeIdToken) return;

    const tick = () => {
      if (document.visibilityState === "visible") {
        void loadEvents(true);
      }
    };

    const intervalId = window.setInterval(tick, POLL_INTERVAL_MS);
    const handleVisibility = () => {
      if (document.visibilityState === "visible") {
        void loadEvents(true);
      }
    };
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [mounted, visibleRangeIso, authRequired, activeIdToken, loadEvents]);

  const calendarEvents: EventInput[] = useMemo(() => {
    return events.map((ev) => {
      const style = getCreatorStyle(ev.creator, allowedEmails);
      return {
        id: ev.id,
        title: ev.title,
        start: toWallDateInZone(ev.start, selectedTz),
        end: toWallDateInZone(ev.end, selectedTz),
        backgroundColor: style.bgHex,
        borderColor: style.borderHex,
        textColor: style.textHex,
        extendedProps: {
          rawEvent: ev,
          creatorStyle: style,
        },
      };
    });
  }, [events, allowedEmails, selectedTz]);

  const handleDatesSet = useCallback((arg: DatesSetArg) => {
    setRangeTitle(arg.view.title);
    setVisibleWallRange((prev) => {
      if (
        prev &&
        prev.start.getTime() === arg.start.getTime() &&
        prev.end.getTime() === arg.end.getTime()
      ) {
        return prev;
      }
      return { start: arg.start, end: arg.end };
    });
  }, []);

  const handleSelectSlot = (arg: DateSelectArg) => {
    const startLocal = formatLocalDateObjToInput(arg.start);
    const endLocal = formatLocalDateObjToInput(arg.end);
    arg.view.calendar.unselect();
    setModalMode({
      kind: "create",
      initialStartLocal: startLocal,
      initialEndLocal: endLocal,
    });
  };

  const handleOpenNewEventModal = () => {
    const now = new Date();
    const rounded = new Date(now);
    const rem = rounded.getMinutes() % 15;
    rounded.setMinutes(rounded.getMinutes() + (rem === 0 ? 15 : 15 - rem), 0, 0);
    const end = new Date(rounded.getTime() + 60 * 60 * 1000);
    setModalMode({
      kind: "create",
      initialStartLocal: formatIsoToLocalInput(rounded.toISOString(), selectedTz),
      initialEndLocal: formatIsoToLocalInput(end.toISOString(), selectedTz),
    });
  };

  const handleEventClick = (arg: EventClickArg) => {
    const rawEvent = arg.event.extendedProps.rawEvent as CalendarEvent | undefined;
    if (!rawEvent) return;
    setHoveredInfo(null);
    setModalMode({ kind: "edit", event: rawEvent });
  };

  const handleNavigate = (action: "today" | "prev" | "next") => {
    const api = calendarRef.current?.getApi();
    if (!api) return;
    if (action === "today") api.today();
    if (action === "prev") api.prev();
    if (action === "next") api.next();
  };

  const handleSwitchView = (view: "timeGridWeek" | "timeGridDay") => {
    const api = calendarRef.current?.getApi();
    setCurrentView(view);
    if (api) {
      api.changeView(view);
    }
  };

  const renderEventContent = (arg: EventContentArg) => {
    const rawEvent = arg.event.extendedProps.rawEvent as CalendarEvent | undefined;
    const style = arg.event.extendedProps.creatorStyle as ReturnType<typeof getCreatorStyle> | undefined;
    if (!rawEvent || !style) {
      return <span className="truncate text-xs font-medium">{arg.event.title}</span>;
    }

    const timeLabel = `${formatTimeInZone(rawEvent.start, selectedTz)}–${formatTimeInZone(rawEvent.end, selectedTz)}`;
    return (
      <div className="flex h-full flex-col justify-between overflow-hidden px-1 py-0.5 text-left leading-tight">
        <div className="flex items-start justify-between gap-1">
          <span className="truncate text-xs font-semibold">{rawEvent.title}</span>
          <span
            className={`shrink-0 rounded px-1 py-0.5 text-[10px] font-bold border ${style.badgeBgClass} ${style.badgeTextClass}`}
          >
            {style.shortTag}
          </span>
        </div>
        <div className="truncate text-[10px] opacity-80">
          {timeLabel} · {getCreatorDisplayName(rawEvent.creator)}
        </div>
      </div>
    );
  };

  if (!mounted) {
    return <CalendarSkeleton />;
  }

  const syncDotClass = authRequired
    ? "bg-amber-500"
    : fetchError
      ? "bg-red-500"
      : isSyncing
        ? "animate-ping bg-indigo-500"
        : "bg-emerald-500";

  const syncStatusText = authRequired
    ? "Sign in required"
    : fetchError
      ? "Sync failed"
      : lastSyncedAt
        ? `Synced ${formatSyncTimeInZone(lastSyncedAt, selectedTz)}`
        : isSyncing
          ? "Syncing..."
          : "Ready";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <Header
        userName={userName}
        userEmail={userEmail}
        userImage={userImage}
        allowedEmails={allowedEmails}
      />

      <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6">
        {authRequired && (
          <div
            role="alert"
            className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900"
          >
            <span>Your Google session expired or needs re-authentication.</span>
            <button
              type="button"
              onClick={() => signIn("google")}
              className="rounded-lg bg-amber-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-amber-700"
            >
              Sign in again
            </button>
          </div>
        )}

        <div className="mb-4 flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-slate-300 bg-white shadow-sm">
              <button
                type="button"
                onClick={() => handleNavigate("prev")}
                aria-label="Previous"
                className="rounded-l-lg px-2.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                &larr;
              </button>
              <button
                type="button"
                onClick={() => handleNavigate("today")}
                className="border-x border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                Today
              </button>
              <button
                type="button"
                onClick={() => handleNavigate("next")}
                aria-label="Next"
                className="rounded-r-lg px-2.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                &rarr;
              </button>
            </div>

            <h2 className="ml-1 text-base font-semibold text-slate-900">{rangeTitle}</h2>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div className="inline-flex rounded-lg border border-slate-300 bg-slate-100 p-0.5">
              <button
                type="button"
                onClick={() => handleSwitchView("timeGridWeek")}
                className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                  currentView === "timeGridWeek"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Week
              </button>
              <button
                type="button"
                onClick={() => handleSwitchView("timeGridDay")}
                className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                  currentView === "timeGridDay"
                    ? "bg-white text-slate-900 shadow-xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                Day
              </button>
            </div>

            <label className="sr-only" htmlFor="calendar-timezone-select">
              Calendar time zone
            </label>
            <select
              id="calendar-timezone-select"
              value={selectedTz}
              onChange={(e) => setSelectedTz(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
            >
              {tzOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>

            <div className="flex items-center gap-2 text-xs text-slate-500">
              <span
                className={`inline-block h-2 w-2 rounded-full ${syncDotClass}`}
                title={syncStatusText}
              />
              <span className="hidden sm:inline">{syncStatusText}</span>
              <button
                type="button"
                onClick={() => void loadEvents(false)}
                disabled={isSyncing || authRequired}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
              >
                {isSyncing ? "Syncing..." : "Refresh"}
              </button>
            </div>

            <button
              type="button"
              onClick={handleOpenNewEventModal}
              className="rounded-lg bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/40"
            >
              + New event
            </button>
          </div>
        </div>

        <div className="relative rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4">
          {fetchError && !authRequired && (
            <div
              role="alert"
              className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
            >
              <span>{fetchError}</span>
              <button
                type="button"
                onClick={() => void loadEvents(false)}
                disabled={isSyncing}
                className="rounded-md bg-red-600 px-3 py-1 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
              >
                Retry
              </button>
            </div>
          )}

          {initialLoading && !fetchError && !authRequired && (
            <div
              aria-label="Loading calendar"
              className="mb-3 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3"
            >
              <div className="h-4 w-40 animate-pulse rounded bg-slate-200" />
              <div className="grid grid-cols-7 gap-2">
                {Array.from({ length: 7 }).map((_, i) => (
                  <div key={i} className="h-10 animate-pulse rounded bg-slate-200/70" />
                ))}
              </div>
            </div>
          )}

          {!initialLoading && !fetchError && !authRequired && events.length === 0 && (
            <div className="mb-3 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs text-slate-600">
              No events scheduled in this range. Click any time slot or{" "}
              <button
                type="button"
                onClick={handleOpenNewEventModal}
                className="font-semibold text-indigo-600 hover:underline"
              >
                New event
              </button>{" "}
              to book one.
            </div>
          )}

          <FullCalendar
            ref={calendarRef}
            plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
            initialView="timeGridWeek"
            headerToolbar={false}
            height="auto"
            allDaySlot={false}
            slotMinTime="07:00:00"
            slotMaxTime="22:00:00"
            slotDuration="00:30:00"
            snapDuration="00:15:00"
            selectable={true}
            selectMirror={true}
            nowIndicator={true}
            now={() => toWallDateInZone(new Date().toISOString(), selectedTz)}
            events={calendarEvents}
            datesSet={handleDatesSet}
            select={handleSelectSlot}
            eventClick={handleEventClick}
            eventContent={renderEventContent}
            eventMouseEnter={(info) => {
              const rawEvent = info.event.extendedProps.rawEvent as CalendarEvent | undefined;
              if (!rawEvent) return;
              const rect = info.el.getBoundingClientRect();
              setHoveredInfo({
                event: rawEvent,
                x: rect.left + rect.width / 2,
                y: rect.top,
              });
            }}
            eventMouseLeave={() => setHoveredInfo(null)}
          />
        </div>
      </main>

      {hoveredInfo && (
        <div
          role="tooltip"
          style={{
            left: Math.max(
              16,
              Math.min(
                hoveredInfo.x,
                (typeof window !== "undefined" ? window.innerWidth : 1024) - 280,
              ),
            ),
            top: Math.max(16, hoveredInfo.y - 8),
          }}
          className="pointer-events-none fixed z-40 w-64 -translate-x-1/2 -translate-y-full rounded-xl border border-slate-200 bg-slate-900 p-3 text-xs text-white shadow-lg"
        >
          <p className="font-semibold">{hoveredInfo.event.title}</p>
          <p className="mt-1 text-slate-300">
            {formatTimeInZone(hoveredInfo.event.start, selectedTz)} –{" "}
            {formatTimeInZone(hoveredInfo.event.end, selectedTz)} ({selectedTz})
          </p>
          <p className="mt-1 text-slate-300">
            Creator: <span className="font-medium text-white">{hoveredInfo.event.creator || "Unknown"}</span>
          </p>
        </div>
      )}

      {modalMode && (
        <EventModal
          mode={modalMode}
          idToken={activeIdToken}
          currentUserEmail={userEmail}
          defaultTimeZone={selectedTz}
          onClose={() => setModalMode(null)}
          onSaved={() => void loadEvents(false)}
          onUnauthorized={() => {
            setModalMode(null);
            setAuthRequired(true);
          }}
          onErrorToast={showToast}
        />
      )}

      {toastError && (
        <div
          role="status"
          className="fixed bottom-4 right-4 z-50 flex items-center gap-3 rounded-xl border border-red-200 bg-red-600 px-4 py-3 text-sm font-medium text-white shadow-lg"
        >
          <span>{toastError}</span>
          <button
            type="button"
            onClick={() => setToastError(null)}
            aria-label="Dismiss notification"
            className="rounded px-1 text-white/80 hover:text-white"
          >
            &times;
          </button>
        </div>
      )}
    </div>
  );
}
