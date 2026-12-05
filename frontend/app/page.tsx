import React from "react";
import dynamic from "next/dynamic";
import { redirect } from "next/navigation";
import { getServerSession } from "next-auth";

import { CalendarSkeleton } from "@/components/CalendarSkeleton";
import { authOptions, getAllowedEmails } from "@/lib/auth";

const CalendarDashboard = dynamic(
  () => import("@/components/CalendarDashboard").then((mod) => mod.CalendarDashboard),
  {
    ssr: false,
    loading: () => <CalendarSkeleton />,
  },
);

export default async function HomePage() {
  const session = await getServerSession(authOptions);

  if (!session?.user?.email || !session.idToken) {
    redirect("/signin");
  }

  const allowedEmails = getAllowedEmails();

  return (
    <CalendarDashboard
      idToken={session.idToken}
      userName={session.user.name}
      userEmail={session.user.email}
      userImage={session.user.image}
      allowedEmails={allowedEmails}
      sessionError={session.error}
    />
  );
}
