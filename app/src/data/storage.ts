import AsyncStorage from "@react-native-async-storage/async-storage";
import { AppSettings, Story } from "../types";

const KEY_FEED = "sd_feed_cache_v1";
const KEY_ETAG = "sd_feed_etag_v1";
const KEY_SAVED = "sd_saved_stories_v1";
const KEY_SETTINGS = "sd_settings_v1";

export const DEFAULT_API_BASE = "https://sikkim-daily-api.onrender.com";

export const DEFAULT_SETTINGS: AppSettings = {
  apiBaseUrl: DEFAULT_API_BASE,
  textScale: "md",
  theme: "system",
  alertsBreaking: true,
  alertsRoads: true,
  alertsWeather: false,
};

export async function loadCachedFeed(): Promise<{ stories: Story[]; etag?: string }> {
  try {
    const [rawFeed, etag] = await Promise.all([
      AsyncStorage.getItem(KEY_FEED),
      AsyncStorage.getItem(KEY_ETAG),
    ]);
    const stories = rawFeed ? (JSON.parse(rawFeed) as Story[]) : [];
    return { stories: Array.isArray(stories) ? stories : [], etag: etag || undefined };
  } catch {
    return { stories: [] };
  }
}

export async function saveCachedFeed(stories: Story[], etag?: string): Promise<void> {
  try {
    await AsyncStorage.setItem(KEY_FEED, JSON.stringify(stories));
    if (etag) await AsyncStorage.setItem(KEY_ETAG, etag);
  } catch {
    // Non-fatal on storage quota pressure
  }
}

export async function loadSavedStories(): Promise<Story[]> {
  try {
    const raw = await AsyncStorage.getItem(KEY_SAVED);
    const parsed = raw ? (JSON.parse(raw) as Story[]) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export async function saveSavedStories(stories: Story[]): Promise<void> {
  try {
    await AsyncStorage.setItem(KEY_SAVED, JSON.stringify(stories));
  } catch {
    // ignore
  }
}

export async function loadSettings(): Promise<AppSettings> {
  try {
    const raw = await AsyncStorage.getItem(KEY_SETTINGS);
    if (!raw) return DEFAULT_SETTINGS;
    return { ...DEFAULT_SETTINGS, ...(JSON.parse(raw) as Partial<AppSettings>) };
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export async function saveSettings(settings: AppSettings): Promise<void> {
  try {
    await AsyncStorage.setItem(KEY_SETTINGS, JSON.stringify(settings));
  } catch {
    // ignore
  }
}
