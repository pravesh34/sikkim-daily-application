import React from "react";
import { FlatList, RefreshControl, StyleSheet, Text, View } from "react-native";
import { FbEmbedCard } from "../components/FbEmbedCard";
import { NewsCard } from "../components/NewsCard";
import { BRAND, Palette } from "../theme";
import { FilterCategory, Story, TextScale } from "../types";

interface Props {
  stories: Story[];
  filter: FilterCategory;
  palette: Palette;
  textScale: TextScale;
  savedIds: Set<string>;
  refreshing: boolean;
  onRefresh: () => void;
  onToggleSave: (story: Story) => void;
  onShare: (story: Story) => void;
}

export function TodayScreen({
  stories,
  filter,
  palette,
  textScale,
  savedIds,
  refreshing,
  onRefresh,
  onToggleSave,
  onShare,
}: Props) {
  const visible = filter === "All" ? stories : stories.filter((s) => s.category === filter);

  return (
    <FlatList
      data={visible}
      keyExtractor={(item) => item.id}
      contentContainerStyle={styles.list}
      showsVerticalScrollIndicator={false}
      refreshControl={
        <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={BRAND.yellow} />
      }
      ListEmptyComponent={
        <View style={[styles.empty, { backgroundColor: palette.card, borderColor: palette.border }]}>
          <Text style={[styles.emptyTitle, { color: palette.text }]}>No stories here yet</Text>
          <Text style={[styles.emptyText, { color: palette.muted }]}>
            Pull down to refresh or pick another category above.
          </Text>
        </View>
      }
      renderItem={({ item }) =>
        item.source === "fb_embed" ? (
          <FbEmbedCard
            story={item}
            palette={palette}
            isSaved={savedIds.has(item.id)}
            onToggleSave={onToggleSave}
          />
        ) : (
          <NewsCard
            story={item}
            palette={palette}
            textScale={textScale}
            isSaved={savedIds.has(item.id)}
            onToggleSave={onToggleSave}
            onShare={onShare}
          />
        )
      }
    />
  );
}

const styles = StyleSheet.create({
  list: { padding: 12, paddingBottom: 24, gap: 14 },
  empty: { padding: 24, borderRadius: 16, borderWidth: 1, alignItems: "center", gap: 6 },
  emptyTitle: { fontFamily: "FiraExtraBold", fontSize: 18 },
  emptyText: { fontSize: 13, textAlign: "center" },
});
