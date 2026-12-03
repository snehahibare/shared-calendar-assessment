import React from "react";
import { redirect } from "next/navigation";
import { getServerSession } from "next-auth";

import { SignInCard } from "@/components/SignInCard";
import { authOptions } from "@/lib/auth";

export default async function SignInPage({
  searchParams,
}: {
  searchParams: { error?: string };
}) {
  const session = await getServerSession(authOptions);
  if (session?.idToken && !session.error) {
    redirect("/");
  }

  return <SignInCard errorCode={searchParams.error} />;
}
