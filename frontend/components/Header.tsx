"use client";

import React from "react";
import { signOut } from "next-auth/react";

import { getCreatorDisplayName, getCreatorStyle } from "@/lib/creators";

interface HeaderProps {
  userName?: string | null;
  userEmail?: string | null;
  userImage?: string | null;
  allowedEmails: string[];
}

export function Header({
  userName,
  userEmail,
  userImage,
  allowedEmails,
}: HeaderProps) {
  const initials = (userName || userEmail || "U").slice(0, 1).toUpperCase();

  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <svg className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                <path
                  fillRule="evenodd"
                  d="M6 2a1 1 0 00-1 1v1H4a2 2 0 00-2 2v10a2 2 0 002 2h12a2 2 0 002-2V6a2 2 0 00-2-2h-1V3a1 1 0 10-2 0v1H7V3a1 1 0 00-1-1zm0 5a1 1 0 000 2h8a1 1 0 100-2H6z"
                  clipRule="evenodd"
                />
              </svg>
            </div>
            <div>
              <h1 className="text-base font-semibold text-slate-900">Shared Calendar</h1>
              <p className="text-xs text-slate-500">Live Google Calendar sync</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2" aria-label="Creator legend">
            {allowedEmails.map((email) => {
              const style = getCreatorStyle(email, allowedEmails);
              return (
                <span
                  key={email}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${style.badgeBgClass} ${style.badgeTextClass}`}
                >
                  <span className={`h-2 w-2 rounded-full ${style.dotClass}`} />
                  <span>{getCreatorDisplayName(email)}</span>
                  <span className="hidden text-[11px] opacity-75 sm:inline">({email})</span>
                </span>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2.5">
            {userImage ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={userImage}
                alt={userName ?? userEmail ?? "User avatar"}
                referrerPolicy="no-referrer"
                className="h-8 w-8 rounded-full border border-slate-200 object-cover"
              />
            ) : (
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-200 text-xs font-semibold text-slate-700">
                {initials}
              </div>
            )}
            <div className="hidden text-right sm:block">
              {userName && <p className="text-sm font-medium text-slate-900">{userName}</p>}
              {userEmail && <p className="text-xs text-slate-500">{userEmail}</p>}
            </div>
          </div>

          <button
            type="button"
            onClick={() => signOut({ callbackUrl: "/signin" })}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
          >
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}
