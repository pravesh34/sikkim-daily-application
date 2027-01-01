import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Pressable, StyleSheet, Text, View, useColorScheme } from "react-native";
import { useFonts } from "expo-font";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { Masthead } from "./src/components/Masthead";
import { ShareCardModal } from "./src/components/ShareCardModal";
import { fetchFeed } from "./src/data/api";
import { SAMPLE_FEED } from "./src/data/sampleFeed";
import {
  DEFAULT_SETTINGS,
  loadCachedFeed,
  loadSavedStories,
  loadSettings,
  saveCachedFeed,
  saveSavedStories,
  saveSettings,
} from "./src/data/storage";
import { SavedScreen } from "./src/screens/SavedScreen";
import { SettingsScreen } from "./src/screens/SettingsScreen";
import { TodayScreen } from "./src/screens/TodayScreen";
import { BRAND, DARK_PALETTE, LIGHT_PALETTE } from "./src/theme";
import { AppSettings, FilterCategory, Story } from "./src/types";

type Tab = "today" | "saved" | "settings";

export default function App() {
  const systemDark = useColorScheme() === "dark";
  const [fontsLoaded] = useFonts({
    FiraExtraBold: require("./assets/fonts/FiraSansCondensed-ExtraBold.ttf"),
    FiraMedium: require("./assets/fonts/FiraSansCondensed-Medium.ttf"),
  });

  const [tab, setTab] = useState<Tab>("today");
  const [filter, setFilter] = useState<FilterCategory>("All");
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS);
  const [stories, setStories] = useState<Story[]>(SAMPLE_FEED);
  const [etag, setEtag] = useState<string | undefined>(undefined);
  const [savedStories, setSavedStories] = useState<Story[]>([]);
  const [banner, setBanner] = useState<string>("");
  const [bannerHidden, setBannerHidden] = useState(false);
  const [offlineLabel, setOfflineLabel] = useState<string>("");
  const [refreshing, setRefreshing] = useState(false);
  const [shareStory, setShareStory] = useState<Story | null>(null);

  const isDark = settings.theme === "system" ? systemDark : settings.theme === "dark";
  const palette = isDark ? DARK_PALETTE : LIGHT_PALETTE;
  const savedIds = useMemo(() => new Set(savedStories.map((s) => s.id)), [savedStories]);

  const refreshFromServer = useCallback(
    async (baseUrl: string, currentEtag?: string) => {
      setRefreshing(true);
      try {
        const res = await fetchFeed(baseUrl, currentEtag);
        if (res.meta?.breaking_banner !== undefined) {
          setBanner(res.meta.breaking_banner);
          setBannerHidden(false);
        }
        if (!res.notModified && res.stories && res.stories.length > 0) {
          setStories(res.stories);
          setEtag(res.etag);
          await saveCachedFeed(res.stories, res.etag);
        }
        setOfflineLabel("");
      } catch {
        setOfflineLabel("Offline");
      } finally {
        setRefreshing(false);
      }
    },
    []
  );

  useEffect(() => {
    (async () => {
      const [loadedSettings, cached, saved] = await Promise.all([
        loadSettings(),
        loadCachedFeed(),
        loadSavedStories(),
      ]);
      setSettings(loadedSettings);
      setSavedStories(saved);
      if (cached.stories.length > 0) {
        setStories(cached.stories);
        setEtag(cached.etag);
      }
      refreshFromServer(loadedSettings.apiBaseUrl, cached.etag);
    })();
  }, [refreshFromServer]);

  const handleToggleSave = useCallback(
    (story: Story) => {
      setSavedStories((prev) => {
        const exists = prev.some((s) => s.id === story.id);
        const next = exists ? prev.filter((s) => s.id !== story.id) : [story, ...prev];
        saveSavedStories(next);
        return next;
      });
    },
    []
  );

  const handleUpdateSettings = useCallback((patch: Partial<AppSettings>) => {
    setSettings((prev) => {
      const next = { ...prev, ...patch };
      saveSettings(next);
      return next;
    });
  }, []);

  if (!fontsLoaded) {
    return <View style={{ flex: 1, backgroundColor: BRAND.navy }} />;
  }

  return (
    <SafeAreaProvider>
      <SafeAreaView style={[styles.safe, { backgroundColor: BRAND.navy }]} edges={["top"]}>
        <StatusBar style="light" />
        <Masthead
          activeFilter={filter}
          onSelectFilter={setFilter}
          showChips={tab === "today"}
          breakingBanner={!bannerHidden ? banner : ""}
          onDismissBanner={() => setBannerHidden(true)}
          offlineLabel={offlineLabel}
        />

        <View style={[styles.body, { backgroundColor: palette.bg }]}>
          {tab === "today" && (
            <TodayScreen
              stories={stories}
              filter={filter}
              palette={palette}
              textScale={settings.textScale}
              savedIds={savedIds}
              refreshing={refreshing}
              onRefresh={() => refreshFromServer(settings.apiBaseUrl, etag)}
              onToggleSave={handleToggleSave}
              onShare={setShareStory}
            />
          )}
          {tab === "saved" && (
            <SavedScreen
              savedStories={savedStories}
              palette={palette}
              textScale={settings.textScale}
              onToggleSave={handleToggleSave}
              onShare={setShareStory}
            />
          )}
          {tab === "settings" && (
            <SettingsScreen
              settings={settings}
              palette={palette}
              onUpdate={handleUpdateSettings}
              onReloadFeed={() => refreshFromServer(settings.apiBaseUrl)}
            />
          )}
        </View>

        <SafeAreaView edges={["bottom"]} style={{ backgroundColor: palette.card }}>
          <View style={[styles.tabs, { borderTopColor: palette.border, backgroundColor: palette.card }]}>
            {(
              [
                ["today", "Today"],
                ["saved", savedStories.length ? `Saved (${savedStories.length})` : "Saved"],
                ["settings", "Settings"],
              ] as [Tab, string][]
            ).map(([key, label]) => {
              const active = tab === key;
              return (
                <Pressable
                  key={key}
                  onPress={() => setTab(key)}
                  style={[styles.tabBtn, active && { backgroundColor: BRAND.navy }]}
                >
                  <Text style={[styles.tabLabel, { color: active ? BRAND.yellow : palette.muted }]}>
                    {label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </SafeAreaView>

        <ShareCardModal story={shareStory} palette={palette} onClose={() => setShareStory(null)} />
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1 },
  body: { flex: 1 },
  tabs: { flexDirection: "row", paddingHorizontal: 10, paddingVertical: 8, borderTopWidth: 1, gap: 6 },
  tabBtn: { flex: 1, paddingVertical: 10, borderRadius: 12, alignItems: "center" },
  tabLabel: { fontSize: 12.5, fontWeight: "800" },
});
