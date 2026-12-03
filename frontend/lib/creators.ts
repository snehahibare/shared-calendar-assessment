export interface CreatorStyle {
  label: string;
  shortTag: string;
  bgHex: string;
  borderHex: string;
  textHex: string;
  badgeBgClass: string;
  badgeTextClass: string;
  dotClass: string;
}

const USER_A_STYLE: Omit<CreatorStyle, "label"> = {
  shortTag: "A",
  bgHex: "#EEF2FF",
  borderHex: "#4F46E5",
  textHex: "#1E1B4B",
  badgeBgClass: "bg-indigo-100 border-indigo-300",
  badgeTextClass: "text-indigo-800",
  dotClass: "bg-indigo-600",
};

const USER_B_STYLE: Omit<CreatorStyle, "label"> = {
  shortTag: "B",
  bgHex: "#ECFDF5",
  borderHex: "#059669",
  textHex: "#064E3B",
  badgeBgClass: "bg-emerald-100 border-emerald-300",
  badgeTextClass: "text-emerald-800",
  dotClass: "bg-emerald-600",
};

const FALLBACK_STYLE: Omit<CreatorStyle, "label"> = {
  shortTag: "?",
  bgHex: "#F1F5F9",
  borderHex: "#64748B",
  textHex: "#0F172A",
  badgeBgClass: "bg-slate-100 border-slate-300",
  badgeTextClass: "text-slate-700",
  dotClass: "bg-slate-500",
};

export function getCreatorDisplayName(email: string): string {
  const clean = email.trim();
  if (!clean) return "Unknown";
  const local = clean.split("@")[0];
  return local || clean;
}

export function getCreatorStyle(creatorEmail: string, allowedEmails: string[]): CreatorStyle {
  const normalized = creatorEmail.trim().toLowerCase();
  const idx = allowedEmails.findIndex((e) => e.trim().toLowerCase() === normalized);
  const label = normalized || "Unknown";

  if (idx === 0) {
    return { ...USER_A_STYLE, label };
  }
  if (idx === 1) {
    return { ...USER_B_STYLE, label };
  }
  return { ...FALLBACK_STYLE, label };
}
