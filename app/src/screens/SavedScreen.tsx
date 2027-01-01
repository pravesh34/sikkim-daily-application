import React from "react";
import { FlatList, StyleSheet, Text, View } from "react-native";
import { FbEmbedCard } from "../components/FbEmbedCard";
import { NewsCard } from "../components/NewsCard";
import { Palette } from "../theme";
import { Story, TextScale } from "../types";

interface Props {
  savedStories: Story[];
  palette: Palette;
  textScale: TextScale;
  onToggleSave: (story: Story) => void;
  onShare: (story: Story) => void;
}

export function SavedScreen({ savedStories, palette, textScale, onToggleSave, onShare }: Props) {
  return (
    <FlatList
      data={savedStories}
      keyExtractor={(item) => item.id}
      contentContainerStyle={styles.list}
      showsVerticalScrollIndicator={false}
      ListEmptyComponent={
        <View style={[styles.empty, { backgroundColor: palette.card, borderColor: palette.border }]}>
          <Text style={[styles.emptyTitle, { color: palette.text }]}>No saved stories yet</Text>
          <Text style={[styles.emptyText, { color: palette.muted }]}>
            Tap Save on any card to keep it handy offline — great for road advisories and notices.
          </Text>
        </View>
      }
      renderItem={({ item }) =>
        item.source === "fb_embed" ? (
          <FbEmbedCard story={item} palette={palette} isSaved onToggleSave={onToggleSave} />
        ) : (
          <NewsCard
            story={item}
            palette={palette}
            textScale={textScale}
            isSaved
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
  emptyText: { fontSize: 13, textAlign: "center", lineHeight: 19 },
});
