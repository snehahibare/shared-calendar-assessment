import React from "react";
import { redirect } from "next/navigation";
import { getServerSession } from "next-auth";

import { CalendarDashboard } from "@/components/CalendarDashboard";
import { authOptions, getAllowedEmails } from "@/lib/auth";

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
