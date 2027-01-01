import React from "react";
import { Image, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { BRAND, formatIstDate } from "../theme";
import { FilterCategory } from "../types";

const LOGO_CLEAR = require("../../assets/logo-clear.png");
const CHIPS: FilterCategory[] = ["All", "Breaking", "Roads", "Weather", "Notice", "Update"];

interface Props {
  activeFilter: FilterCategory;
  onSelectFilter: (cat: FilterCategory) => void;
  showChips: boolean;
  breakingBanner?: string;
  onDismissBanner?: () => void;
  offlineLabel?: string;
}

export function Masthead({
  activeFilter,
  onSelectFilter,
  showChips,
  breakingBanner,
  onDismissBanner,
  offlineLabel,
}: Props) {
  return (
    <View style={styles.container}>
      <View style={styles.topRow}>
        <View style={styles.brandRow}>
          <Image source={LOGO_CLEAR} style={styles.logo} resizeMode="contain" />
          <View style={styles.titleCol}>
            <Text style={styles.brandText} numberOfLines={1}>
              THE <Text style={{ color: BRAND.yellow }}>SIKKIM DAILY</Text>
            </Text>
            <Text style={styles.dateText} numberOfLines={1}>
              {formatIstDate()} · Sikkim
            </Text>
          </View>
        </View>
        {offlineLabel ? (
          <View style={styles.statusPill}>
            <Text style={styles.statusText}>{offlineLabel}</Text>
          </View>
        ) : null}
      </View>

      <View style={styles.yellowBar} />

      {showChips && (
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.chipsRow}
          style={styles.chipsStrip}
        >
          {CHIPS.map((cat) => {
            const active = activeFilter === cat;
            return (
              <Pressable
                key={cat}
                onPress={() => onSelectFilter(cat)}
                style={[styles.chip, active && styles.chipActive]}
              >
                <Text style={[styles.chipText, active && styles.chipTextActive]}>{cat}</Text>
              </Pressable>
            );
          })}
        </ScrollView>
      )}

      {breakingBanner ? (
        <View style={styles.banner}>
          <Text style={styles.bannerText} numberOfLines={2}>
            ● {breakingBanner}
          </Text>
          {onDismissBanner ? (
            <Pressable onPress={onDismissBanner} hitSlop={8}>
              <Text style={styles.bannerDismiss}>Hide</Text>
            </Pressable>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { backgroundColor: BRAND.navy },
  topRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: 14,
    paddingVertical: 10,
    gap: 10,
  },
  brandRow: { flexDirection: "row", alignItems: "center", gap: 10, flex: 1 },
  logo: { width: 54, height: 40 },
  titleCol: { flex: 1 },
  brandText: {
    fontFamily: "FiraExtraBold",
    fontSize: 17,
    letterSpacing: 0.4,
    color: "#FFFFFF",
  },
  dateText: { fontSize: 12, color: BRAND.mutedDark, marginTop: 1 },
  statusPill: {
    backgroundColor: "rgba(255,255,255,0.12)",
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
  },
  statusText: { fontSize: 11, color: BRAND.cream, fontWeight: "600" },
  yellowBar: { height: 3, backgroundColor: BRAND.yellow },
  chipsStrip: { backgroundColor: BRAND.deep },
  chipsRow: { paddingHorizontal: 12, paddingVertical: 8, gap: 8 },
  chip: {
    paddingHorizontal: 13,
    paddingVertical: 6,
    borderRadius: 999,
    backgroundColor: "rgba(255,255,255,0.10)",
    borderWidth: 1,
    borderColor: "rgba(255,255,255,0.12)",
  },
  chipActive: { backgroundColor: BRAND.yellow, borderColor: BRAND.yellow },
  chipText: { fontSize: 12, fontWeight: "600", color: "#E5ECF2" },
  chipTextActive: { color: BRAND.deep, fontWeight: "800" },
  banner: {
    backgroundColor: BRAND.red,
    paddingHorizontal: 14,
    paddingVertical: 8,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 10,
  },
  bannerText: { color: "#FFFFFF", fontSize: 12, fontWeight: "700", flex: 1 },
  bannerDismiss: { color: "rgba(255,255,255,0.9)", fontSize: 12, fontWeight: "700", textDecorationLine: "underline" },
});
