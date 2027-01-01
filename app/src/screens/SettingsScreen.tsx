import React, { useState } from "react";
import { Linking, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from "react-native";
import { BRAND, Palette } from "../theme";
import { AppSettings, TextScale, ThemeChoice } from "../types";

interface Props {
  settings: AppSettings;
  palette: Palette;
  onUpdate: (next: Partial<AppSettings>) => void;
  onReloadFeed: () => void;
}

export function SettingsScreen({ settings, palette, onUpdate, onReloadFeed }: Props) {
  const [urlDraft, setUrlDraft] = useState(settings.apiBaseUrl);

  return (
    <ScrollView contentContainerStyle={styles.wrap} showsVerticalScrollIndicator={false}>
      <View style={[styles.card, { backgroundColor: palette.card, borderColor: palette.border }]}>
        <Text style={[styles.title, { color: palette.text }]}>Reading Text Size</Text>
        <Text style={[styles.desc, { color: palette.muted }]}>Adjust headline and summary size on feed cards.</Text>
        <View style={styles.row}>
          {(
            [
              ["sm", "Compact"],
              ["md", "Normal"],
              ["lg", "Large"],
            ] as [TextScale, string][]
          ).map(([val, label]) => {
            const active = settings.textScale === val;
            return (
              <Pressable
                key={val}
                onPress={() => onUpdate({ textScale: val })}
                style={[
                  styles.pill,
                  {
                    backgroundColor: active ? BRAND.navy : palette.bg,
                    borderColor: active ? BRAND.navy : palette.border,
                  },
                ]}
              >
                <Text style={{ fontSize: 13, fontWeight: "700", color: active ? BRAND.yellow : palette.text }}>
                  {label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      <View style={[styles.card, { backgroundColor: palette.card, borderColor: palette.border }]}>
        <Text style={[styles.title, { color: palette.text }]}>Appearance</Text>
        <View style={styles.row}>
          {(
            [
              ["system", "Auto"],
              ["light", "Paper"],
              ["dark", "Night"],
            ] as [ThemeChoice, string][]
          ).map(([val, label]) => {
            const active = settings.theme === val;
            return (
              <Pressable
                key={val}
                onPress={() => onUpdate({ theme: val })}
                style={[
                  styles.pill,
                  {
                    backgroundColor: active ? BRAND.navy : palette.bg,
                    borderColor: active ? BRAND.navy : palette.border,
                  },
                ]}
              >
                <Text style={{ fontSize: 13, fontWeight: "700", color: active ? BRAND.yellow : palette.text }}>
                  {label}
                </Text>
              </Pressable>
            );
          })}
        </View>
      </View>

      <View style={[styles.card, { backgroundColor: palette.card, borderColor: palette.border }]}>
        <Text style={[styles.title, { color: palette.text }]}>Alert Topics</Text>
        <Text style={[styles.desc, { color: palette.muted }]}>Choose which alerts you care about (ready for FCM topics).</Text>
        {[
          { key: "alertsBreaking" as const, label: "Breaking News" },
          { key: "alertsRoads" as const, label: "Roads & Highway Closures" },
          { key: "alertsWeather" as const, label: "Weather Warnings" },
        ].map(({ key, label }) => (
          <View key={key} style={styles.toggleRow}>
            <Text style={[styles.toggleLabel, { color: palette.text }]}>{label}</Text>
            <Switch
              value={settings[key]}
              onValueChange={(v) => onUpdate({ [key]: v })}
              trackColor={{ false: palette.border, true: BRAND.navy }}
              thumbColor={settings[key] ? BRAND.yellow : "#FFFFFF"}
            />
          </View>
        ))}
      </View>

      <View style={[styles.card, { backgroundColor: palette.card, borderColor: palette.border }]}>
        <Text style={[styles.title, { color: palette.text }]}>Share a News Tip</Text>
        <Text style={[styles.desc, { color: palette.muted }]}>
          Spotted a roadblock or local update? Message The Sikkim Daily newsroom directly.
        </Text>
        <Pressable
          onPress={() =>
            Linking.openURL("https://wa.me/?text=News%20tip%20for%20The%20Sikkim%20Daily%3A%20").catch(() => undefined)
          }
          style={[styles.primaryBtn, { backgroundColor: BRAND.navy }]}
        >
          <Text style={{ color: BRAND.yellow, fontSize: 13.5, fontWeight: "800" }}>Send Tip on WhatsApp</Text>
        </Pressable>
      </View>

      <View style={[styles.card, { backgroundColor: palette.card, borderColor: palette.border }]}>
        <Text style={[styles.title, { color: palette.text }]}>Feed Server Address</Text>
        <Text style={[styles.desc, { color: palette.muted }]}>Points to your Render API URL (no login needed).</Text>
        <TextInput
          value={urlDraft}
          onChangeText={setUrlDraft}
          autoCapitalize="none"
          autoCorrect={false}
          placeholder="https://sikkim-daily-api.onrender.com"
          placeholderTextColor={palette.muted}
          style={[styles.input, { color: palette.text, borderColor: palette.border, backgroundColor: palette.bg }]}
        />
        <Pressable
          onPress={() => {
            onUpdate({ apiBaseUrl: urlDraft.trim() });
            setTimeout(onReloadFeed, 50);
          }}
          style={[styles.primaryBtn, { backgroundColor: BRAND.yellow }]}
        >
          <Text style={{ color: BRAND.deep, fontSize: 13, fontWeight: "800" }}>Save &amp; Refresh Feed</Text>
        </Pressable>
      </View>

      <Text style={[styles.foot, { color: palette.muted }]}>
        The Sikkim Daily · Reader Edition v1.0.0{"\n"}Tiny JSON feed · Cards rendered on your phone when shared
      </Text>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  wrap: { padding: 12, paddingBottom: 32, gap: 12 },
  card: { borderRadius: 16, borderWidth: 1, padding: 14, gap: 10 },
  title: { fontFamily: "FiraExtraBold", fontSize: 17 },
  desc: { fontSize: 12.5, lineHeight: 18 },
  row: { flexDirection: "row", gap: 8 },
  pill: { flex: 1, paddingVertical: 10, borderRadius: 11, borderWidth: 1, alignItems: "center" },
  toggleRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingVertical: 2 },
  toggleLabel: { fontSize: 13.5, fontWeight: "600" },
  primaryBtn: { paddingVertical: 12, borderRadius: 12, alignItems: "center" },
  input: { borderWidth: 1, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 9, fontSize: 13 },
  foot: { textAlign: "center", fontSize: 12, lineHeight: 18, paddingTop: 6 },
});
