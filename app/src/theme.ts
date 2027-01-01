import { Category } from "./types";

/** Brand colors matching news-tool cards.py & Android Theme.kt */
export const BRAND = {
  navy: "#0B2740",
  deep: "#071421",
  ink: "#030F1C",
  cream: "#FFF9EE",
  paper: "#F3ECDF",
  paperCard: "#FFFDF8",
  yellow: "#FFD84D",
  yellowStrong: "#FFCC2E",
  red: "#D71920",
  coral: "#FF9075",
  sky: "#4A9ED6",
  mutedDark: "#9FB0BF",
  mutedLight: "#566672",
  borderLight: "#E6DAC7",
  borderDark: "#1C3D58",
  handle: "@thesikkimdaily",
};

export interface Palette {
  bg: string;
  card: string;
  text: string;
  muted: string;
  border: string;
  chipBg: string;
}

export const LIGHT_PALETTE: Palette = {
  bg: BRAND.paper,
  card: BRAND.paperCard,
  text: BRAND.navy,
  muted: BRAND.mutedLight,
  border: BRAND.borderLight,
  chipBg: "#EAE0CF",
};

export const DARK_PALETTE: Palette = {
  bg: BRAND.ink,
  card: "#0B2033",
  text: "#FFF6E6",
  muted: "#A9B7C3",
  border: BRAND.borderDark,
  chipBg: "#12304A",
};

export const CATEGORY_STYLE: Record<Category, { bg: string; fg: string; label: string }> = {
  Breaking: { bg: BRAND.red, fg: "#FFFFFF", label: "BREAKING" },
  Roads: { bg: BRAND.coral, fg: BRAND.deep, label: "ROAD UPDATE" },
  Weather: { bg: BRAND.sky, fg: "#FFFFFF", label: "WEATHER" },
  Notice: { bg: "#FFF8ED", fg: BRAND.navy, label: "NOTICE" },
  Update: { bg: BRAND.yellow, fg: BRAND.deep, label: "UPDATE" },
};

export function highlightWordCount(headline: string, override?: number): number {
  const words = headline.trim().split(/\s+/).filter(Boolean);
  if (typeof override === "number" && override >= 0 && override < words.length) {
    return override;
  }
  if (words.length < 3) return 0;
  return Math.max(2, Math.floor(words.length * 0.3 + 0.5));
}

export function timeAgo(iso: string): string {
  const ts = new Date(iso).getTime();
  if (!Number.isFinite(ts)) return "Recent";
  const mins = Math.max(1, Math.round((Date.now() - ts) / 60000));
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.round(hrs / 24)}d ago`;
}

export function formatIstDate(iso?: string): string {
  try {
    const dt = iso ? new Date(iso) : new Date();
    return dt.toLocaleDateString("en-IN", {
      day: "numeric",
      month: "short",
      year: "numeric",
      timeZone: "Asia/Kolkata",
    });
  } catch {
    return "Today";
  }
}
