import React, { useRef, useState } from "react";
import { Alert, Modal, Image as RNImage, Pressable, StyleSheet, Text, View } from "react-native";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import * as MediaLibrary from "expo-media-library";
import * as Sharing from "expo-sharing";
import ViewShot from "react-native-view-shot";
import { BRAND, CATEGORY_STYLE, Palette, formatIstDate, highlightWordCount } from "../theme";
import { ShareFormat, Story } from "../types";
import { FallbackArt } from "./FallbackArt";

const LOGO_CLEAR = require("../../assets/logo-clear.png");

interface Props {
  story: Story | null;
  palette: Palette;
  onClose: () => void;
}

/** Captures a sharp 4:5 or 9:16 branded PNG on-device ONLY when the user taps Share / Save. */
export function ShareCardModal({ story, palette, onClose }: Props) {
  const shotRef = useRef<ViewShot>(null);
  const [format, setFormat] = useState<ShareFormat>("post");
  const [imgFailed, setImgFailed] = useState(false);
  const [busy, setBusy] = useState(false);

  if (!story) return null;
  const isStory = format === "story";
  const cat = CATEGORY_STYLE[story.category] || CATEGORY_STYLE.Update;
  const words = story.headline.trim().split(/\s+/);
  const goldN = highlightWordCount(story.headline, story.highlight_words);
  const showRemote = Boolean(story.img_url) && !imgFailed;

  async function captureUri(): Promise<string> {
    if (!shotRef.current?.capture) throw new Error("Card renderer not ready");
    return shotRef.current.capture();
  }

  async function handleShare() {
    setBusy(true);
    try {
      const uri = await captureUri();
      const canShare = await Sharing.isAvailableAsync();
      if (!canShare) {
        Alert.alert("Share unavailable", "Use Save PNG to keep this card in your gallery.");
        return;
      }
      await Sharing.shareAsync(uri, { mimeType: "image/png", dialogTitle: story?.headline });
    } catch (err) {
      Alert.alert("Could not share", err instanceof Error ? err.message : "Try again.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSave() {
    setBusy(true);
    try {
      const perm = await MediaLibrary.requestPermissionsAsync();
      if (!perm.granted) {
        Alert.alert("Permission needed", "Allow Photos access to save the card.");
        return;
      }
      const uri = await captureUri();
      await MediaLibrary.saveToLibraryAsync(uri);
      Alert.alert("Saved!", "The Sikkim Daily card is now in your gallery.");
    } catch (err) {
      Alert.alert("Could not save", err instanceof Error ? err.message : "Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal visible animationType="fade" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={[styles.sheet, { backgroundColor: palette.card, borderColor: palette.border }]}>
          <View style={styles.header}>
            <Text style={[styles.title, { color: palette.text }]}>Share News Card</Text>
            <Pressable onPress={onClose} style={[styles.closeBtn, { borderColor: palette.border }]}>
              <Text style={{ color: palette.text, fontSize: 12, fontWeight: "700" }}>Close</Text>
            </Pressable>
          </View>

          <View style={[styles.switcher, { backgroundColor: palette.bg, borderColor: palette.border }]}>
            {(["post", "story"] as ShareFormat[]).map((fmt) => (
              <Pressable
                key={fmt}
                onPress={() => setFormat(fmt)}
                style={[styles.switchItem, format === fmt && { backgroundColor: BRAND.navy }]}
              >
                <Text
                  style={{
                    fontSize: 12,
                    fontWeight: "800",
                    color: format === fmt ? BRAND.yellow : palette.muted,
                  }}
                >
                  {fmt === "post" ? "Post 4:5" : "Story 9:16"}
                </Text>
              </Pressable>
            ))}
          </View>

          <View style={styles.previewWrap}>
            <ViewShot
              ref={shotRef}
              options={{
                format: "png",
                quality: 1,
                width: 1080,
                height: isStory ? 1920 : 1350,
              }}
              style={[styles.canvas, { aspectRatio: isStory ? 9 / 16 : 4 / 5, height: isStory ? 340 : 320 }]}
            >
              <FallbackArt category={story.category} />
              {showRemote && (
                <Image
                  source={{ uri: story.img_url }}
                  style={StyleSheet.absoluteFill}
                  contentFit="cover"
                  cachePolicy="memory-disk"
                  onError={() => setImgFailed(true)}
                />
              )}
              <LinearGradient colors={["rgba(7,20,33,0.7)", "rgba(7,20,33,0)"]} style={styles.topFade} />
              <LinearGradient
                colors={["rgba(7,20,33,0)", "rgba(7,20,33,0.92)", "rgba(7,20,33,0.98)"]}
                style={styles.bottomFade}
              />

              <View style={[styles.overlay, isStory && { paddingTop: 28, paddingBottom: 34 }]}>
                <View style={styles.topBar}>
                  <RNImage source={LOGO_CLEAR} style={styles.logo} resizeMode="contain" />
                  <Text style={styles.updateLabel}>
                    News <Text style={{ color: BRAND.yellow }}>Update</Text>
                  </Text>
                </View>

                <View style={styles.stack}>
                  <View style={[styles.badge, { backgroundColor: cat.bg }]}>
                    <Text style={[styles.badgeText, { color: cat.fg }]}>{cat.label}</Text>
                  </View>
                  <Text style={styles.headline} numberOfLines={4}>
                    {words.map((w, idx) => (
                      <Text key={idx} style={{ color: idx < goldN ? BRAND.yellow : "#FFFFFF" }}>
                        {w}
                        {idx < words.length - 1 ? " " : ""}
                      </Text>
                    ))}
                  </Text>
                  {story.summary ? (
                    <Text style={styles.summary} numberOfLines={2}>
                      {story.summary}
                    </Text>
                  ) : null}
                  <View style={styles.footerMeta}>
                    <Text style={styles.metaText}>{BRAND.handle}</Text>
                    <Text style={styles.metaText}>
                      {story.district} · {formatIstDate(story.published_at)}
                    </Text>
                  </View>
                </View>
              </View>
              <View style={styles.bottomYellow} />
            </ViewShot>
          </View>

          <View style={styles.actions}>
            <Pressable
              disabled={busy}
              onPress={handleSave}
              style={[styles.btn, { backgroundColor: BRAND.navy }]}
            >
              <Text style={[styles.btnText, { color: BRAND.cream }]}>{busy ? "…" : "Save PNG"}</Text>
            </Pressable>
            <Pressable
              disabled={busy}
              onPress={handleShare}
              style={[styles.btn, { backgroundColor: BRAND.yellow }]}
            >
              <Text style={[styles.btnText, { color: BRAND.deep }]}>{busy ? "Rendering…" : "Share Now"}</Text>
            </Pressable>
          </View>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: "rgba(3,15,28,0.8)", justifyContent: "center", padding: 14 },
  sheet: { borderRadius: 20, borderWidth: 1, padding: 14, gap: 12 },
  header: { flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  title: { fontFamily: "FiraExtraBold", fontSize: 18 },
  closeBtn: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 8, borderWidth: 1 },
  switcher: { flexDirection: "row", borderRadius: 12, padding: 4, borderWidth: 1, gap: 4 },
  switchItem: { flex: 1, paddingVertical: 8, borderRadius: 9, alignItems: "center" },
  previewWrap: { alignItems: "center", justifyContent: "center" },
  canvas: { backgroundColor: BRAND.navy, overflow: "hidden", borderRadius: 8 },
  topFade: { position: "absolute", top: 0, left: 0, right: 0, height: "25%" },
  bottomFade: { position: "absolute", bottom: 0, left: 0, right: 0, height: "64%" },
  overlay: { flex: 1, justifyContent: "space-between", padding: 12 },
  topBar: { flexDirection: "row", justifyContent: "space-between", alignItems: "flex-start" },
  logo: { width: 52, height: 38 },
  updateLabel: { fontFamily: "FiraExtraBold", fontSize: 12, color: "#FFFFFF", paddingTop: 4 },
  stack: { gap: 5 },
  badge: { alignSelf: "flex-start", paddingHorizontal: 7, paddingVertical: 2.5, borderRadius: 2 },
  badgeText: { fontFamily: "FiraExtraBold", fontSize: 9, letterSpacing: 0.6 },
  headline: { fontFamily: "FiraExtraBold", fontSize: 18, lineHeight: 20 },
  summary: { fontFamily: "FiraMedium", fontSize: 10, lineHeight: 13, color: "#F1F5F9" },
  footerMeta: { flexDirection: "row", justifyContent: "space-between", paddingTop: 2 },
  metaText: { fontFamily: "FiraMedium", fontSize: 9, color: "#CDD6DE" },
  bottomYellow: { position: "absolute", left: 0, right: 0, bottom: 0, height: 4, backgroundColor: BRAND.yellow },
  actions: { flexDirection: "row", gap: 8 },
  btn: { flex: 1, paddingVertical: 12, borderRadius: 12, alignItems: "center" },
  btnText: { fontSize: 13.5, fontWeight: "800" },
});
