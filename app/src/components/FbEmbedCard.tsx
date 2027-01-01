import React, { useState } from "react";
import { Linking, Pressable, StyleSheet, Text, View } from "react-native";
import { WebView } from "react-native-webview";
import { BRAND, Palette, timeAgo } from "../theme";
import { Story } from "../types";

interface Props {
  story: Story;
  palette: Palette;
  isSaved: boolean;
  onToggleSave: (story: Story) => void;
}

/** Framed public social post card. Never stores expiring fbcdn links and disables PNG export. */
export function FbEmbedCard({ story, palette, isSaved, onToggleSave }: Props) {
  const [showEmbed, setShowEmbed] = useState(false);
  const postUrl = story.media_url || story.article_url || "";
  const safePostUrl = postUrl.startsWith("https://") ? postUrl : "";
  const embedSrc = safePostUrl
    ? `https://www.facebook.com/plugins/post.php?href=${encodeURIComponent(safePostUrl)}&show_text=true&width=360`
    : "";

  return (
    <View style={[styles.card, { backgroundColor: palette.card, borderColor: palette.border }]}>
      <View style={styles.topRow}>
        <View style={styles.badge}>
          <Text style={styles.badgeText}>SOCIAL POST</Text>
        </View>
        <Text style={[styles.meta, { color: palette.muted }]}>
          {story.district} · {timeAgo(story.published_at)}
        </Text>
      </View>

      <Text style={[styles.headline, { color: palette.text }]}>{story.headline}</Text>
      {story.summary ? (
        <Text style={[styles.summary, { color: palette.muted }]}>{story.summary}</Text>
      ) : null}

      {showEmbed && embedSrc ? (
        <View style={[styles.webWrap, { borderColor: palette.border }]}>
          <WebView
            source={{ uri: embedSrc }}
            style={styles.web}
            javaScriptEnabled
            originWhitelist={["https://*"]}
            startInLoadingState
          />
        </View>
      ) : null}

      <View style={[styles.footer, { borderTopColor: palette.border }]}>
        <Pressable
          onPress={() => onToggleSave(story)}
          style={[
            styles.btn,
            isSaved
              ? { backgroundColor: BRAND.yellow, borderColor: BRAND.yellow }
              : { backgroundColor: palette.bg, borderColor: palette.border },
          ]}
        >
          <Text style={[styles.btnText, { color: isSaved ? BRAND.deep : palette.text }]}>
            {isSaved ? "★ Saved" : "☆ Save"}
          </Text>
        </Pressable>

        {safePostUrl && !showEmbed ? (
          <Pressable
            onPress={() => setShowEmbed(true)}
            style={[styles.btn, { backgroundColor: palette.bg, borderColor: palette.border }]}
          >
            <Text style={[styles.btnText, { color: palette.text }]}>Preview</Text>
          </Pressable>
        ) : null}

        {safePostUrl ? (
          <Pressable
            onPress={() => Linking.openURL(safePostUrl).catch(() => undefined)}
            style={[styles.btn, { backgroundColor: BRAND.navy, borderColor: BRAND.navy }]}
          >
            <Text style={[styles.btnText, { color: BRAND.cream }]}>Open Post</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderRadius: 18, borderWidth: 1, padding: 14, gap: 10 },
  topRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8 },
  badge: { backgroundColor: BRAND.navy, paddingHorizontal: 9, paddingVertical: 4, borderRadius: 4 },
  badgeText: { fontFamily: "FiraExtraBold", fontSize: 11, color: BRAND.yellow, letterSpacing: 0.6 },
  meta: { fontSize: 12 },
  headline: { fontFamily: "FiraExtraBold", fontSize: 21, lineHeight: 25 },
  summary: { fontFamily: "FiraMedium", fontSize: 13.5, lineHeight: 19 },
  webWrap: { height: 320, borderRadius: 12, overflow: "hidden", borderWidth: 1 },
  web: { flex: 1, backgroundColor: "#FFFFFF" },
  footer: { flexDirection: "row", gap: 8, paddingTop: 10, borderTopWidth: 1 },
  btn: { flex: 1, paddingVertical: 10, borderRadius: 11, borderWidth: 1, alignItems: "center" },
  btnText: { fontSize: 12.5, fontWeight: "800" },
});
