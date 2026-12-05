"use client";

import React, { useEffect, useMemo, useState } from "react";

import { ConflictBanner } from "@/components/ConflictBanner";
import {
  ApiError,
  CalendarEvent,
  ConflictError,
  ConflictItem,
  SlotSuggestion,
  UnauthorizedError,
  createEvent,
  deleteEvent,
  updateEvent,
} from "@/lib/api";
import {
  buildIsoWithOffset,
  buildTimeZoneOptions,
  formatDateTimeInZone,
  formatIsoToLocalInput,
  getBrowserTimeZone,
} from "@/lib/datetime";

export type EventModalMode =
  | { kind: "create"; initialStartLocal: string; initialEndLocal: string }
  | { kind: "edit"; event: CalendarEvent };

interface EventModalProps {
  mode: EventModalMode;
  idToken: string;
  currentUserEmail: string;
  defaultTimeZone: string;
  onClose: () => void;
  onSaved: () => void;
  onUnauthorized: () => void;
  onErrorToast: (message: string) => void;
}

export function EventModal({
  mode,
  idToken,
  currentUserEmail,
  defaultTimeZone,
  onClose,
  onSaved,
  onUnauthorized,
  onErrorToast,
}: EventModalProps) {
  const [browserTz, setBrowserTz] = useState<string>("UTC");
  const tzOptions = useMemo(() => buildTimeZoneOptions(browserTz), [browserTz]);

  useEffect(() => {
    setBrowserTz(getBrowserTimeZone());
  }, []);

  const isEdit = mode.kind === "edit";
  const existingEvent = isEdit ? mode.event : null;
  const isOwner =
    !existingEvent ||
    existingEvent.creator.trim().toLowerCase() === currentUserEmail.trim().toLowerCase();

  const [timeZone, setTimeZone] = useState<string>(defaultTimeZone);
  const [title, setTitle] = useState<string>(existingEvent?.title ?? "");
  const [startLocal, setStartLocal] = useState<string>(() =>
    existingEvent
      ? formatIsoToLocalInput(existingEvent.start, defaultTimeZone)
      : mode.kind === "create"
        ? mode.initialStartLocal
        : "",
  );
  const [endLocal, setEndLocal] = useState<string>(() =>
    existingEvent
      ? formatIsoToLocalInput(existingEvent.end, defaultTimeZone)
      : mode.kind === "create"
        ? mode.initialEndLocal
        : "",
  );
  const [description, setDescription] = useState<string>(existingEvent?.description ?? "");

  const [validationError, setValidationError] = useState<string | null>(null);
  const [conflicts, setConflicts] = useState<ConflictItem[]>([]);
  const [suggestions, setSuggestions] = useState<SlotSuggestion[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !submitting) {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, submitting]);

  const handleTimeZoneChange = (nextTz: string) => {
    try {
      if (startLocal) {
        const startIso = buildIsoWithOffset(startLocal, timeZone);
        setStartLocal(formatIsoToLocalInput(startIso, nextTz));
      }
      if (endLocal) {
        const endIso = buildIsoWithOffset(endLocal, timeZone);
        setEndLocal(formatIsoToLocalInput(endIso, nextTz));
      }
    } catch {
      // Keep current local inputs if partially typed.
    }
    setTimeZone(nextTz);
  };

  const submitWithTimes = async (startIso: string, endIso: string) => {
    setValidationError(null);
    setConflicts([]);
    setSuggestions([]);

    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setValidationError("Title is required.");
      return;
    }

    const startDate = new Date(startIso);
    const endDate = new Date(endIso);
    if (Number.isNaN(startDate.getTime()) || Number.isNaN(endDate.getTime())) {
      setValidationError("Please provide valid start and end times.");
      return;
    }
    if (endDate <= startDate) {
      setValidationError("End time must be strictly after start time.");
      return;
    }

    setSubmitting(true);
    try {
      if (existingEvent) {
        await updateEvent(idToken, existingEvent.id, {
          title: trimmedTitle,
          start: startIso,
          end: endIso,
          timezone: timeZone,
          description,
        });
      } else {
        await createEvent(idToken, {
          title: trimmedTitle,
          start: startIso,
          end: endIso,
          timezone: timeZone,
          description,
        });
      }
      onSaved();
      onClose();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorized();
        return;
      }
      if (err instanceof ConflictError) {
        setConflicts(err.conflicts);
        setSuggestions(err.suggestions);
        return;
      }
      const message =
        err instanceof ApiError ? err.message : "Failed to save event. Please try again.";
      setValidationError(message);
      onErrorToast(message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleFormSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!isOwner) return;

    try {
      const startIso = buildIsoWithOffset(startLocal, timeZone);
      const endIso = buildIsoWithOffset(endLocal, timeZone);
      await submitWithTimes(startIso, endIso);
    } catch {
      setValidationError("Please provide valid start and end dates.");
    }
  };

  const handleSelectSuggestion = async (slot: SlotSuggestion) => {
    const nextStartLocal = formatIsoToLocalInput(slot.start, timeZone);
    const nextEndLocal = formatIsoToLocalInput(slot.end, timeZone);
    setStartLocal(nextStartLocal);
    setEndLocal(nextEndLocal);

    const startIso = buildIsoWithOffset(nextStartLocal, timeZone);
    const endIso = buildIsoWithOffset(nextEndLocal, timeZone);
    await submitWithTimes(startIso, endIso);
  };

  const handleConfirmDelete = async () => {
    if (!existingEvent || !isOwner) return;
    setSubmitting(true);
    setValidationError(null);
    try {
      await deleteEvent(idToken, existingEvent.id);
      onSaved();
      onClose();
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthorized();
        return;
      }
      const message =
        err instanceof ApiError ? err.message : "Failed to delete event. Please try again.";
      setValidationError(message);
      onErrorToast(message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="event-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget && !submitting) {
          onClose();
        }
      }}
    >
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
          <div>
            <h2 id="event-modal-title" className="text-lg font-semibold text-slate-900">
              {isEdit ? (isOwner ? "Edit event" : "Event details") : "New event"}
            </h2>
            {existingEvent && (
              <p className="mt-0.5 text-xs text-slate-500">
                Created by <span className="font-medium text-slate-700">{existingEvent.creator || "Unknown"}</span>
                {existingEvent.created_at
                  ? ` · ${formatDateTimeInZone(existingEvent.created_at, timeZone)}`
                  : ""}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600 focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <svg className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
              <path
                fillRule="evenodd"
                d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z"
                clipRule="evenodd"
              />
            </svg>
          </button>
        </div>

        <form onSubmit={handleFormSubmit} className="space-y-4 px-6 py-5">
          {!isOwner && existingEvent && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-900">
              Read-only: This event belongs to {existingEvent.creator}. Only its creator can edit
              or delete it.
            </div>
          )}

          {validationError && (
            <div
              role="alert"
              className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-800"
            >
              {validationError}
            </div>
          )}

          <ConflictBanner
            conflicts={conflicts}
            suggestions={suggestions}
            timeZone={timeZone}
            onSelectSlot={handleSelectSuggestion}
            disabled={submitting}
          />

          <div>
            <label htmlFor="event-title" className="block text-sm font-medium text-slate-700">
              Title <span className="text-red-500">*</span>
            </label>
            <input
              id="event-title"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              disabled={!isOwner || submitting}
              placeholder="e.g. Design review"
              maxLength={500}
              required
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-50 disabled:text-slate-600"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="event-start" className="block text-sm font-medium text-slate-700">
                Start
              </label>
              <input
                id="event-start"
                type="datetime-local"
                value={startLocal}
                onChange={(e) => setStartLocal(e.target.value)}
                disabled={!isOwner || submitting}
                required
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-50 disabled:text-slate-600"
              />
            </div>

            <div>
              <label htmlFor="event-end" className="block text-sm font-medium text-slate-700">
                End
              </label>
              <input
                id="event-end"
                type="datetime-local"
                value={endLocal}
                onChange={(e) => setEndLocal(e.target.value)}
                disabled={!isOwner || submitting}
                required
                className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-50 disabled:text-slate-600"
              />
            </div>
          </div>

          <div>
            <label htmlFor="event-timezone" className="block text-sm font-medium text-slate-700">
              Time Zone
            </label>
            <select
              id="event-timezone"
              value={timeZone}
              onChange={(e) => handleTimeZoneChange(e.target.value)}
              disabled={!isOwner || submitting}
              className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-50 disabled:text-slate-600"
            >
              {tzOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="event-description" className="block text-sm font-medium text-slate-700">
              Description
            </label>
            <textarea
              id="event-description"
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={!isOwner || submitting}
              placeholder="Optional agenda or meeting link"
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-xs focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-50 disabled:text-slate-600"
            />
          </div>

          {confirmingDelete && existingEvent && isOwner ? (
            <div className="flex flex-col gap-3 rounded-lg border border-red-200 bg-red-50 p-3.5 sm:flex-row sm:items-center sm:justify-between">
              <span className="text-xs font-medium text-red-900">
                Delete &ldquo;{existingEvent.title}&rdquo;? This removes it from Google Calendar.
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setConfirmingDelete(false)}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={handleConfirmDelete}
                  className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-700 disabled:opacity-50"
                >
                  {submitting ? "Deleting..." : "Confirm Delete"}
                </button>
              </div>
            </div>
          ) : (
            <div className="flex items-center justify-between border-t border-slate-100 pt-4">
              {isEdit && isOwner ? (
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setConfirmingDelete(true)}
                  className="rounded-lg border border-red-200 px-3.5 py-2 text-sm font-medium text-red-600 transition hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-500/30 disabled:opacity-50"
                >
                  Delete
                </button>
              ) : (
                <div />
              )}

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={onClose}
                  className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-slate-400/30 disabled:opacity-50"
                >
                  {isOwner ? "Cancel" : "Close"}
                </button>
                {isOwner && (
                  <button
                    type="submit"
                    disabled={submitting}
                    className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500/40 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {submitting ? "Saving..." : isEdit ? "Save changes" : "Create event"}
                  </button>
                )}
              </div>
            </div>
          )}
        </form>
      </div>
    </div>
  );
}
