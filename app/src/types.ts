export type Category = "Breaking" | "Roads" | "Weather" | "Notice" | "Update";
export type FilterCategory = "All" | Category;
export type TextScale = "sm" | "md" | "lg";
export type ThemeChoice = "system" | "light" | "dark";
export type ShareFormat = "post" | "story";

export interface Story {
  id: string;
  source: "image" | "fb_embed";
  category: Category;
  template?: string;
  district: string;
  published_at: string;
  headline: string;
  summary?: string;
  img_url?: string;
  media_url?: string;
  article_url?: string;
  credit?: string;
  highlight_words?: number;
  unconfirmed?: boolean;
  pinned?: boolean;
}

export interface FeedMeta {
  version: number;
  updated_at: string;
  breaking_banner: string;
  min_app_version: string;
  published_count: number;
}

export interface AppSettings {
  apiBaseUrl: string;
  textScale: TextScale;
  theme: ThemeChoice;
  alertsBreaking: boolean;
  alertsRoads: boolean;
  alertsWeather: boolean;
}
