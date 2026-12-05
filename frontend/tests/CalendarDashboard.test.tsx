import React from "react";
import { TextDecoder, TextEncoder } from "node:util";
import { act, render, screen, waitFor } from "@testing-library/react";
import { hydrateRoot } from "react-dom/client";

if (!globalThis.TextEncoder) {
  globalThis.TextEncoder = TextEncoder as typeof globalThis.TextEncoder;
}
if (!globalThis.TextDecoder) {
  globalThis.TextDecoder = TextDecoder as typeof globalThis.TextDecoder;
}

// eslint-disable-next-line @typescript-eslint/no-require-imports
const { renderToString } = require("react-dom/server") as typeof import("react-dom/server");

jest.mock("@fullcalendar/react", () => {
  const MockFullCalendar = React.forwardRef(function MockFullCalendar(
    props: {
      datesSet?: (arg: { start: Date; end: Date; view: { title: string } }) => void;
    },
    _ref: React.Ref<unknown>,
  ) {
    React.useEffect(() => {
      const now = new Date();
      const start = new Date(now.getFullYear(), now.getMonth(), now.getDate() - now.getDay());
      const end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 7);
      props.datesSet?.({
        start,
        end,
        view: { title: "Current Week" },
      });
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []);
    return <div data-testid="mock-fullcalendar" />;
  });
  return { __esModule: true, default: MockFullCalendar };
});

jest.mock("@fullcalendar/daygrid", () => ({ __esModule: true, default: {} }));
jest.mock("@fullcalendar/timegrid", () => ({ __esModule: true, default: {} }));
jest.mock("@fullcalendar/interaction", () => ({ __esModule: true, default: {} }));

const mockUseSession = jest.fn();
jest.mock("next-auth/react", () => ({
  useSession: () => mockUseSession(),
  signIn: jest.fn(),
  signOut: jest.fn(),
}));

import { CalendarDashboard } from "@/components/CalendarDashboard";

describe("CalendarDashboard", () => {
  const originalFetch = global.fetch;
  const originalApiUrl = process.env.NEXT_PUBLIC_API_URL;

  beforeEach(() => {
    process.env.NEXT_PUBLIC_API_URL = "https://backend.example.railway.app/";
    mockUseSession.mockReturnValue({
      data: {
        idToken: "google-id-token-123",
        user: { email: "alice@example.com", name: "Alice" },
      },
      status: "authenticated",
    });
  });

  afterEach(() => {
    global.fetch = originalFetch;
    process.env.NEXT_PUBLIC_API_URL = originalApiUrl;
    jest.resetAllMocks();
  });

  it("fetches GET /events with NEXT_PUBLIC_API_URL and Bearer idToken on mount", async () => {
    const fetchMock = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => [],
    });
    global.fetch = fetchMock as unknown as typeof fetch;

    render(
      <CalendarDashboard
        idToken="google-id-token-123"
        userName="Alice"
        userEmail="alice@example.com"
        allowedEmails={["alice@example.com", "bob@example.com"]}
      />,
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/^https:\/\/backend\.example\.railway\.app\/events\?start=.*&end=.*/);
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer google-id-token-123");

    await waitFor(() => {
      expect(screen.queryByLabelText("Loading calendar")).not.toBeInTheDocument();
    });
  });

  it("shows a clear error state and Retry button instead of endless skeleton when fetch fails", async () => {
    const fetchMock = jest.fn().mockRejectedValue(new Error("Network error"));
    global.fetch = fetchMock as unknown as typeof fetch;

    render(
      <CalendarDashboard
        idToken="google-id-token-123"
        userName="Alice"
        userEmail="alice@example.com"
        allowedEmails={["alice@example.com", "bob@example.com"]}
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    });
    expect(screen.queryByLabelText("Loading calendar")).not.toBeInTheDocument();
    expect(screen.getByText("Sync failed")).toBeInTheDocument();
  });

  it("shows a clear auth error state when session has no idToken", async () => {
    mockUseSession.mockReturnValue({
      data: { user: { email: "alice@example.com" } },
      status: "authenticated",
    });
    const fetchMock = jest.fn();
    global.fetch = fetchMock as unknown as typeof fetch;

    render(
      <CalendarDashboard
        idToken=""
        userName="Alice"
        userEmail="alice@example.com"
        allowedEmails={["alice@example.com", "bob@example.com"]}
      />,
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Sign in again" })).toBeInTheDocument();
    });
    expect(fetchMock).not.toHaveBeenCalled();
    expect(screen.queryByLabelText("Loading calendar")).not.toBeInTheDocument();
    expect(screen.getByText("Sign in required")).toBeInTheDocument();
  });

  it("hydrates SSR HTML with zero React hydration warnings even when server and client timezones differ", async () => {
    const fetchMock = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => [],
    });
    global.fetch = fetchMock as unknown as typeof fetch;

    const realDateTimeFormat = Intl.DateTimeFormat;
    const errorSpy = jest.spyOn(console, "error").mockImplementation(() => {});

    // Simulate server SSR in UTC
    jest.spyOn(Intl, "DateTimeFormat").mockImplementation(
      ((locale?: string | string[], options?: Intl.DateTimeFormatOptions) => {
        const instance = new realDateTimeFormat(locale, options);
        return {
          ...instance,
          format: instance.format.bind(instance),
          formatToParts: instance.formatToParts.bind(instance),
          resolvedOptions: () => ({ ...instance.resolvedOptions(), timeZone: "UTC" }),
        };
      }) as typeof Intl.DateTimeFormat,
    );

    const element = (
      <CalendarDashboard
        idToken="google-id-token-123"
        userName="Alice"
        userEmail="alice@example.com"
        allowedEmails={["alice@example.com", "bob@example.com"]}
      />
    );
    const ssrHtml = renderToString(element);

    // Simulate client hydration in Asia/Calcutta
    jest.spyOn(Intl, "DateTimeFormat").mockImplementation(
      ((locale?: string | string[], options?: Intl.DateTimeFormatOptions) => {
        const instance = new realDateTimeFormat(locale, options);
        return {
          ...instance,
          format: instance.format.bind(instance),
          formatToParts: instance.formatToParts.bind(instance),
          resolvedOptions: () => ({ ...instance.resolvedOptions(), timeZone: "Asia/Calcutta" }),
        };
      }) as typeof Intl.DateTimeFormat,
    );

    const container = document.createElement("div");
    container.innerHTML = ssrHtml;
    document.body.appendChild(container);

    let root: ReturnType<typeof hydrateRoot> | undefined;
    await act(async () => {
      root = hydrateRoot(container, element);
    });

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });

    expect(errorSpy).not.toHaveBeenCalled();

    await act(async () => {
      root?.unmount();
    });
    container.remove();
    errorSpy.mockRestore();
    jest.restoreAllMocks();
  });
});
