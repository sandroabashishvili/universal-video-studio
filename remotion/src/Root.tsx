import React from "react";
import { Composition, Still } from "remotion";
import { HessenReel, ReelCover } from "./HessenReel";
import type { ReelProps } from "./types";

const defaultProps: ReelProps = {
  brandName: "HESSEN AKTUELL",
  dateLabel: "30.11.2026",
  website: "sandro-abashishvili.de/hessen-aktuell",
  logoFile: "",
  coverHook: "3 wichtige Meldungen heute",
  showSubtitles: true,
  fps: 30,
  width: 1080,
  height: 1920,
  theme: {
    bgTop: "#0B1324",
    bgBottom: "#111F38",
    accent: "#E11D48",
    accentSecondary: "#38BDF8",
    cardBg: "#0B1220",
    textPrimary: "#F8FAFC",
    textSecondary: "#CBD5E1",
  },
  scenes: [
    {
      kind: "intro",
      badge: "TAGESÜBERBLICK",
      title: "Hessen Aktuell",
      body: "3 wichtige Meldungen aus der Region",
      source: "",
      mediaFile: "",
      audioFile: "",
      durationFrames: 120,
      zoomDirection: "in",
      subtitles: [],
    },
  ],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="HessenReel"
        component={HessenReel}
        fps={30}
        width={1080}
        height={1920}
        durationInFrames={300}
        defaultProps={defaultProps}
        calculateMetadata={({ props }) => {
          const total = Math.max(
            30,
            props.scenes.reduce((acc, s) => acc + Math.max(30, s.durationFrames), 0)
          );
          return {
            durationInFrames: total,
            fps: props.fps || 30,
            width: props.width || 1080,
            height: props.height || 1920,
          };
        }}
      />
      <Still
        id="ReelCover"
        component={ReelCover}
        width={1080}
        height={1920}
        defaultProps={defaultProps}
        calculateMetadata={({ props }) => ({
          width: props.width || 1080,
          height: props.height || 1920,
        })}
      />
    </>
  );
};
