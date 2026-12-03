import type { NextAuthOptions } from "next-auth";
import type { JWT } from "next-auth/jwt";
import GoogleProvider from "next-auth/providers/google";

const REFRESH_BUFFER_MS = 5 * 60 * 1000;

export function getAllowedEmails(): string[] {
  const raw = process.env.ALLOWED_EMAILS ?? "";
  return raw
    .split(",")
    .map((email) => email.trim().toLowerCase())
    .filter(Boolean);
}

function decodeJwtExpiryMs(jwtToken: string | undefined): number | undefined {
  if (!jwtToken) return undefined;
  const parts = jwtToken.split(".");
  if (parts.length < 2) return undefined;
  try {
    const payload = JSON.parse(
      Buffer.from(parts[1], "base64url").toString("utf-8"),
    ) as { exp?: number };
    return typeof payload.exp === "number" ? payload.exp * 1000 : undefined;
  } catch {
    return undefined;
  }
}

async function refreshGoogleIdToken(token: JWT): Promise<JWT> {
  if (!token.refreshToken) {
    return { ...token, error: "RefreshTokenError" };
  }

  try {
    const params = new URLSearchParams({
      client_id: process.env.GOOGLE_CLIENT_ID ?? "",
      client_secret: process.env.GOOGLE_CLIENT_SECRET ?? "",
      grant_type: "refresh_token",
      refresh_token: token.refreshToken,
    });

    const response = await fetch("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: params.toString(),
    });

    const refreshed = (await response.json()) as {
      id_token?: string;
      expires_in?: number;
      refresh_token?: string;
      error?: string;
    };

    if (!response.ok || !refreshed.id_token) {
      return { ...token, error: "RefreshTokenError" };
    }

    const expiresAtMs =
      decodeJwtExpiryMs(refreshed.id_token) ??
      Date.now() + (refreshed.expires_in ?? 3600) * 1000;

    return {
      ...token,
      idToken: refreshed.id_token,
      idTokenExpiresAt: expiresAtMs,
      refreshToken: refreshed.refresh_token ?? token.refreshToken,
      error: undefined,
    };
  } catch {
    return { ...token, error: "RefreshTokenError" };
  }
}

export const authOptions: NextAuthOptions = {
  providers: [
    GoogleProvider({
      clientId: process.env.GOOGLE_CLIENT_ID ?? "",
      clientSecret: process.env.GOOGLE_CLIENT_SECRET ?? "",
      authorization: {
        params: {
          scope: "openid email profile",
          access_type: "offline",
          prompt: "consent",
        },
      },
    }),
  ],
  session: {
    strategy: "jwt",
  },
  pages: {
    signIn: "/signin",
    error: "/signin",
  },
  callbacks: {
    async signIn({ user }) {
      const email = user.email?.trim().toLowerCase();
      if (!email) return false;
      const allowed = getAllowedEmails();
      return allowed.includes(email);
    },
    async jwt({ token, account }) {
      if (account) {
        const idToken = account.id_token;
        const expiresAtMs =
          decodeJwtExpiryMs(idToken) ??
          (account.expires_at ? account.expires_at * 1000 : Date.now() + 3600 * 1000);

        return {
          ...token,
          idToken,
          refreshToken: account.refresh_token ?? token.refreshToken,
          idTokenExpiresAt: expiresAtMs,
          error: undefined,
        };
      }

      if (
        token.idToken &&
        token.idTokenExpiresAt &&
        Date.now() < token.idTokenExpiresAt - REFRESH_BUFFER_MS
      ) {
        return token;
      }

      return refreshGoogleIdToken(token);
    },
    async session({ session, token }) {
      session.idToken = token.idToken;
      session.error = token.error;
      return session;
    },
  },
};
