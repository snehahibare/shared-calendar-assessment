export interface CalendarEvent {
  id: string;
  title: string;
  start: string;
  end: string;
  timezone?: string | null;
  description: string;
  creator: string;
  created_at?: string | null;
}

export interface CreateEventInput {
  title: string;
  start: string;
  end: string;
  timezone: string;
  description?: string;
}

export interface UpdateEventInput {
  title?: string;
  start?: string;
  end?: string;
  timezone?: string;
  description?: string;
}

export interface ConflictItem {
  id?: string | null;
  title: string;
  creator: string;
  start: string;
  end: string;
}

export interface SlotSuggestion {
  start: string;
  end: string;
}

export interface ConflictResponseBody {
  conflict: true;
  conflicts: ConflictItem[];
  suggestions: SlotSuggestion[];
}

export interface AvailabilityResponse {
  date: string;
  timezone: string;
  duration_minutes: number;
  slots: SlotSuggestion[];
  fewer_than_two: boolean;
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export class UnauthorizedError extends ApiError {
  constructor(message = "Session expired or unauthorized. Please sign in again.") {
    super(401, message);
    this.name = "UnauthorizedError";
  }
}

export class ConflictError extends ApiError {
  conflicts: ConflictItem[];
  suggestions: SlotSuggestion[];

  constructor(body: ConflictResponseBody) {
    super(409, "Scheduling conflict detected");
    this.name = "ConflictError";
    this.conflicts = body.conflicts ?? [];
    this.suggestions = body.suggestions ?? [];
  }
}

function getApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").trim().replace(/\/+$/, "");
}

async function apiRequest<T>(
  path: string,
  idToken: string,
  init: RequestInit = {},
): Promise<T> {
  if (!idToken) {
    throw new UnauthorizedError("Missing authentication token.");
  }

  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${idToken}`);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (response.status === 401 || response.status === 403) {
    throw new UnauthorizedError(
      response.status === 403
        ? "Your account is not authorized to access this calendar."
        : "Your session expired. Please sign in again.",
    );
  }

  if (response.status === 409) {
    const body = (await response.json()) as ConflictResponseBody;
    throw new ConflictError(body);
  }

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (typeof errBody.detail === "string" && errBody.detail) {
        detail = errBody.detail;
      }
    } catch {
      // Ignore JSON parse errors on non-JSON error responses.
    }
    throw new ApiError(response.status, detail);
  }

  return (await response.json()) as T;
}

export async function fetchEvents(
  idToken: string,
  params: { start: string; end: string },
): Promise<CalendarEvent[]> {
  const qs = new URLSearchParams({
    start: params.start,
    end: params.end,
  });
  return apiRequest<CalendarEvent[]>(`/events?${qs.toString()}`, idToken);
}

export async function createEvent(
  idToken: string,
  payload: CreateEventInput,
): Promise<CalendarEvent> {
  return apiRequest<CalendarEvent>("/events", idToken, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateEvent(
  idToken: string,
  eventId: string,
  payload: UpdateEventInput,
): Promise<CalendarEvent> {
  return apiRequest<CalendarEvent>(`/events/${encodeURIComponent(eventId)}`, idToken, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteEvent(
  idToken: string,
  eventId: string,
): Promise<{ deleted: boolean; id: string }> {
  return apiRequest<{ deleted: boolean; id: string }>(
    `/events/${encodeURIComponent(eventId)}`,
    idToken,
    { method: "DELETE" },
  );
}

export async function fetchAvailability(
  idToken: string,
  date: string,
  durationMinutes = 30,
): Promise<AvailabilityResponse> {
  const qs = new URLSearchParams({
    date,
    duration_minutes: String(durationMinutes),
  });
  return apiRequest<AvailabilityResponse>(`/availability?${qs.toString()}`, idToken);
}
