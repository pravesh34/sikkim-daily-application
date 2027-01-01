import React, { useState } from "react";
import { Image as RNImage, Pressable, StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { BRAND, CATEGORY_STYLE, Palette, highlightWordCount, timeAgo } from "../theme";
import { Story, TextScale } from "../types";
import { FallbackArt } from "./FallbackArt";

const LOGO_CLEAR = require("../../assets/logo-clear.png");

const SCALE_MAP: Record<TextScale, { hl: number; lh: number; sum: number }> = {
  sm: { hl: 22, lh: 25, sum: 12.5 },
  md: { hl: 25, lh: 28, sum: 13.5 },
  lg: { hl: 28, lh: 31, sum: 15 },
};

interface Props {
  story: Story;
  palette: Palette;
  textScale: TextScale;
  isSaved: boolean;
  onToggleSave: (story: Story) => void;
  onShare: (story: Story) => void;
}

/** Live UI news card — never creates bitmaps while scrolling. */
export function NewsCard({ story, palette, textScale, isSaved, onToggleSave, onShare }: Props) {
  const [imgFailed, setImgFailed] = useState(false);
  const cat = CATEGORY_STYLE[story.category] || CATEGORY_STYLE.Update;
  const sizes = SCALE_MAP[textScale];
  const words = story.headline.trim().split(/\s+/);
  const goldN = highlightWordCount(story.headline, story.highlight_words);
  const showRemote = Boolean(story.img_url) && !imgFailed;

  return (
    <View style={[styles.wrap, { backgroundColor: palette.card, borderColor: palette.border }]}>
      <View style={styles.hero}>
        <FallbackArt category={story.category} />
        {showRemote && (
          <Image
            source={{ uri: story.img_url }}
            style={StyleSheet.absoluteFill}
            contentFit="cover"
            contentPosition="center"
            cachePolicy="memory-disk"
            transition={180}
            onError={() => setImgFailed(true)}
          />
        )}

        {/* Top navy fade */}
        <LinearGradient
          colors={["rgba(7,20,33,0.72)", "rgba(7,20,33,0)"]}
          style={styles.topFade}
        />
        {/* Bottom navy fade */}
        <LinearGradient
          colors={["rgba(7,20,33,0)", "rgba(7,20,33,0.88)", "rgba(7,20,33,0.97)"]}
          locations={[0, 0.55, 1]}
          style={styles.bottomFade}
        />

        <View style={styles.overlay}>
          <View style={styles.topBar}>
            <RNImage source={LOGO_CLEAR} style={styles.cardLogo} resizeMode="contain" />
            <Text style={styles.updateLabel}>
              News <Text style={{ color: BRAND.yellow }}>Update</Text>
            </Text>
          </View>

          <View style={styles.stack}>
            <View style={[styles.badge, { backgroundColor: cat.bg }]}>
              <Text style={[styles.badgeText, { color: cat.fg }]}>{cat.label}</Text>
            </View>

            <Text style={[styles.headline, { fontSize: sizes.hl, lineHeight: sizes.lh }]} numberOfLines={4}>
              {words.map((w, idx) => (
                <Text key={`${story.id}-w-${idx}`} style={{ color: idx < goldN ? BRAND.yellow : "#FFFFFF" }}>
                  {w}
                  {idx < words.length - 1 ? " " : ""}
                </Text>
              ))}
            </Text>

            {story.summary ? (
              <Text style={[styles.summary, { fontSize: sizes.sum }]} numberOfLines={2}>
                {story.summary}
              </Text>
            ) : null}

            {story.unconfirmed ? (
              <Text style={styles.unconfirmed}>Reported · awaiting official confirmation</Text>
            ) : null}

            <View style={styles.footerMeta}>
              <Text style={styles.metaText}>{BRAND.handle}</Text>
              <Text style={styles.metaText} numberOfLines={1}>
                {story.district} · {timeAgo(story.published_at)}
              </Text>
            </View>
          </View>
        </View>
      </View>

      {/* One-tap Save / Share Card strip */}
      <View style={[styles.actions, { borderTopColor: palette.border }]}>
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
        <Pressable
          onPress={() => onShare(story)}
          style={[styles.btn, { backgroundColor: BRAND.navy, borderColor: BRAND.navy }]}
        >
          <Text style={[styles.btnText, { color: BRAND.cream }]}>Share Card</Text>
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { borderRadius: 18, overflow: "hidden", borderWidth: 1 },
  hero: { aspectRatio: 4 / 5, width: "100%", backgroundColor: BRAND.navy, overflow: "hidden" },
  topFade: { position: "absolute", top: 0, left: 0, right: 0, height: "25%" },
  bottomFade: { position: "absolute", bottom: 0, left: 0, right: 0, height: "62%" },
  overlay: { flex: 1, justifyContent: "space-between", padding: 14 },
  topBar: { flexDirection: "row", alignItems: "flex-start", justifyContent: "space-between" },
  cardLogo: { width: 72, height: 52 },
  updateLabel: { fontFamily: "FiraExtraBold", fontSize: 15, color: "#FFFFFF", paddingTop: 6 },
  stack: { gap: 7 },
  badge: { alignSelf: "flex-start", paddingHorizontal: 10, paddingVertical: 4, borderRadius: 3 },
  badgeText: { fontFamily: "FiraExtraBold", fontSize: 11, letterSpacing: 0.7 },
  headline: { fontFamily: "FiraExtraBold", letterSpacing: -0.2 },
  summary: { fontFamily: "FiraMedium", color: "#F1F5F9", lineHeight: 19 },
  unconfirmed: { fontSize: 12, fontWeight: "700", color: BRAND.yellow },
  footerMeta: { flexDirection: "row", justifyContent: "space-between", gap: 8, paddingTop: 4 },
  metaText: { fontFamily: "FiraMedium", fontSize: 12, color: "#CDD6DE" },
  actions: { flexDirection: "row", gap: 8, padding: 10, borderTopWidth: 1 },
  btn: {
    flex: 1,
    paddingVertical: 11,
    borderRadius: 12,
    borderWidth: 1,
    alignItems: "center",
    justifyContent: "center",
  },
  btnText: { fontSize: 13, fontWeight: "800" },
});
