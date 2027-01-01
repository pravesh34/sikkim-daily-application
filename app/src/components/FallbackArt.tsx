import React from "react";
import { StyleSheet } from "react-native";
import Svg, { Circle, Defs, Line, LinearGradient, Path, Rect, Stop } from "react-native-svg";
import { Category } from "../types";

interface Props {
  category: Category;
}

const GRADIENTS: Record<Category, [string, string, string]> = {
  Breaking: ["#0B2740", "#3B1422", "#071421"],
  Roads: ["#10283A", "#223D52", "#071421"],
  Weather: ["#0A2844", "#1C4E73", "#071421"],
  Notice: ["#0B2740", "#173854", "#071421"],
  Update: ["#10283A", "#0B3B4F", "#071421"],
};

/** Bundled offline SVG backgrounds — zero network dependency, sharp at every DPI. */
export function FallbackArt({ category }: Props) {
  const [c1, c2, c3] = GRADIENTS[category] || GRADIENTS.Update;
  return (
    <Svg
      viewBox="0 0 1080 1350"
      preserveAspectRatio="xMidYMid slice"
      style={StyleSheet.absoluteFill}
    >
      <Defs>
        <LinearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
          <Stop offset="0%" stopColor={c1} />
          <Stop offset="55%" stopColor={c2} />
          <Stop offset="100%" stopColor={c3} />
        </LinearGradient>
      </Defs>
      <Rect width="1080" height="1350" fill="url(#bg)" />

      {category === "Breaking" && (
        <>
          <Circle cx="830" cy="290" r="220" fill="#D71920" fillOpacity={0.24} />
          <Path d="M0 720 L210 520 L400 680 L670 430 L920 640 L1080 540 L1080 1350 L0 1350Z" fill="#0B2740" fillOpacity={0.68} />
          <Path d="M0 860 L260 660 L540 820 L810 610 L1080 760 L1080 1350 L0 1350Z" fill="#071421" fillOpacity={0.88} />
        </>
      )}

      {category === "Roads" && (
        <>
          <Path d="M0 680 L250 470 L500 640 L760 440 L1080 620 L1080 1350 L0 1350Z" fill="#0B2033" fillOpacity={0.72} />
          <Path d="M180 1350 Q480 960 610 810 Q700 710 590 620" stroke="#FF9075" strokeOpacity={0.45} strokeWidth={28} fill="none" />
          <Path d="M180 1350 Q480 960 610 810 Q700 710 590 620" stroke="#FFD84D" strokeOpacity={0.7} strokeWidth={5} strokeDasharray="28,24" fill="none" />
        </>
      )}

      {category === "Weather" && (
        <>
          <Circle cx="300" cy="300" r="170" fill="#BAE6FD" fillOpacity={0.12} />
          <Circle cx="760" cy="250" r="190" fill="#7DD3FC" fillOpacity={0.1} />
          <Line x1="190" y1="430" x2="120" y2="630" stroke="#BAE6FD" strokeOpacity={0.28} strokeWidth={3} />
          <Line x1="380" y1="400" x2="310" y2="620" stroke="#BAE6FD" strokeOpacity={0.28} strokeWidth={3} />
          <Line x1="590" y1="440" x2="520" y2="650" stroke="#BAE6FD" strokeOpacity={0.28} strokeWidth={3} />
          <Line x1="790" y1="400" x2="720" y2="620" stroke="#BAE6FD" strokeOpacity={0.28} strokeWidth={3} />
          <Path d="M0 780 L280 560 L540 730 L820 530 L1080 690 L1080 1350 L0 1350Z" fill="#071421" fillOpacity={0.74} />
        </>
      )}

      {category === "Notice" && (
        <>
          <Circle cx="540" cy="360" r="240" fill="#FFD84D" fillOpacity={0.12} />
          <Rect x="140" y="540" width="800" height="12" rx="6" fill="#FFD84D" fillOpacity={0.24} />
          <Rect x="140" y="600" width="600" height="12" rx="6" fill="#FFF8ED" fillOpacity={0.14} />
          <Rect x="140" y="660" width="680" height="12" rx="6" fill="#FFF8ED" fillOpacity={0.12} />
        </>
      )}

      {category === "Update" && (
        <>
          <Circle cx="780" cy="290" r="190" fill="#FFD84D" fillOpacity={0.14} />
          <Path d="M0 740 L240 540 L470 700 L740 490 L960 660 L1080 580 L1080 1350 L0 1350Z" fill="#0B2740" fillOpacity={0.72} />
          <Path d="M0 890 L300 710 L620 860 L900 680 L1080 800 L1080 1350 L0 1350Z" fill="#071421" fillOpacity={0.88} />
        </>
      )}
    </Svg>
  );
}
