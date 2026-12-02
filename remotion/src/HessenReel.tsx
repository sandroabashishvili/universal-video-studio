import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import type { ReelProps, RemotionScene, SubtitleChunk, ThemeProps } from "./types";

const FONT_STACK =
  '"DejaVu Sans", "Liberation Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';

const KaraokeSubtitles: React.FC<{
  chunks: SubtitleChunk[];
  fps: number;
  accentColor: string;
  isVertical: boolean;
}> = ({ chunks, fps, accentColor, isVertical }) => {
  const frame = useCurrentFrame();
  const sec = frame / fps;

  const active = chunks.find((c) => sec >= c.startSec && sec <= c.endSec + 0.12);
  if (!active) return null;

  const chunkStartFrame = Math.round(active.startSec * fps);
  const pop = spring({
    frame: Math.max(0, frame - chunkStartFrame),
    fps,
    config: { damping: 16, stiffness: 220, mass: 0.6 },
  });

  // Safe zone: bottom 275px on 9:16 stays cleanly above TikTok / Reels / Shorts UI controls
  return (
    <div
      style={{
        position: "absolute",
        left: isVertical ? 56 : 120,
        right: isVertical ? 110 : 120,
        bottom: isVertical ? 275 : 54,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          background: "rgba(7, 11, 20, 0.88)",
          border: "1px solid rgba(255, 255, 255, 0.16)",
          boxShadow: "0 16px 40px rgba(0, 0, 0, 0.55)",
          borderRadius: 22,
          padding: isVertical ? "16px 28px" : "14px 26px",
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "10px 18px",
          transform: `translateY(${interpolate(pop, [0, 1], [14, 0])}px) scale(${interpolate(pop, [0, 1], [0.95, 1])})`,
          opacity: interpolate(pop, [0, 1], [0, 1]),
        }}
      >
        {active.words.map((w, i) => {
          const isCurrent = sec >= w.startSec - 0.03 && sec <= w.endSec + 0.08;
          const isPast = sec > w.endSec + 0.08;
          return (
            <span
              key={`${i}-${w.word}`}
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 42 : 36,
                fontWeight: 800,
                lineHeight: 1.2,
                color: isCurrent ? "#FBBF24" : isPast ? "#F8FAFC" : "#CBD5E1",
                textShadow: isCurrent
                  ? `0 0 22px ${accentColor}88, 0 2px 6px rgba(0,0,0,0.8)`
                  : "0 2px 6px rgba(0,0,0,0.7)",
                transform: isCurrent ? "scale(1.06)" : "scale(1.0)",
                display: "inline-block",
              }}
            >
              {w.word}
            </span>
          );
        })}
      </div>
    </div>
  );
};

const SceneView: React.FC<{
  scene: RemotionScene;
  sceneIdx: number;
  totalScenes: number;
  brandName: string;
  dateLabel: string;
  website: string;
  logoFile: string;
  coverHook?: string;
  showSubtitles: boolean;
  theme: ThemeProps;
}> = ({
  scene,
  sceneIdx,
  totalScenes,
  brandName,
  dateLabel,
  website,
  logoFile,
  coverHook,
  showSubtitles,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isVertical = height > width;
  const dur = Math.max(scene.durationFrames, 1);

  // CRITICAL: Scene 0 starts at full opacity=1 on Frame 0 so platforms never grab a black thumbnail!
  const fadeIn =
    sceneIdx === 0
      ? 1
      : interpolate(frame, [0, 9], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
  const fadeOut =
    sceneIdx === totalScenes - 1
      ? interpolate(frame, [Math.max(1, dur - 8), dur], [1, 0.85], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : interpolate(frame, [Math.max(1, dur - 9), dur], [1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
  const sceneOpacity = Math.min(fadeIn, fadeOut);

  // Continuous silky Ken Burns zoom + gentle drift
  const scale =
    scene.zoomDirection === "out"
      ? interpolate(frame, [0, dur], [1.13, 1.02], { extrapolateRight: "clamp" })
      : interpolate(frame, [0, dur], [1.02, 1.13], { extrapolateRight: "clamp" });
  const panX =
    sceneIdx % 2 === 0
      ? interpolate(frame, [0, dur], [-14, 14], { extrapolateRight: "clamp" })
      : interpolate(frame, [0, dur], [14, -14], { extrapolateRight: "clamp" });

  // On Scene 0 (Intro), keep Frame 0 immediately legible and bold, with subtle entrance boost
  const isFirst = sceneIdx === 0;
  const cardSpring = isFirst
    ? 1
    : spring({
        frame: Math.max(0, frame - 3),
        fps,
        config: { damping: 15, stiffness: 140, mass: 0.9 },
      });
  const badgeSpring = isFirst
    ? 1
    : spring({
        frame: Math.max(0, frame - 7),
        fps,
        config: { damping: 14, stiffness: 185, mass: 0.7 },
      });
  const titleSpring = isFirst
    ? 1
    : spring({
        frame: Math.max(0, frame - 11),
        fps,
        config: { damping: 16, stiffness: 155, mass: 0.8 },
      });
  const bodySpring = isFirst
    ? interpolate(frame, [0, 12], [0.85, 1], { extrapolateRight: "clamp" })
    : spring({
        frame: Math.max(0, frame - 16),
        fps,
        config: { damping: 17, stiffness: 140, mass: 0.85 },
      });
  const dividerWidth = isFirst
    ? interpolate(frame, [0, 18], [90, 185], { extrapolateRight: "clamp" })
    : interpolate(
        spring({ frame: Math.max(0, frame - 14), fps, config: { damping: 18, stiffness: 120 } }),
        [0, 1],
        [0, 130]
      );

  const pulse = 0.55 + 0.45 * Math.sin((frame / fps) * Math.PI * 2.2);
  const currentProgress = Math.min(1, Math.max(0, frame / dur));

  const padX = isVertical ? 58 : 84;
  const accentGrad = `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`;
  const accentVertGrad = `linear-gradient(180deg, ${theme.accent}, ${theme.accentSecondary})`;

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(165deg, ${theme.bgTop}, ${theme.bgBottom})`,
        opacity: sceneOpacity,
        overflow: "hidden",
      }}
    >
      {/* Layer 1: Animated AI-painted background image */}
      {scene.mediaFile ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={staticFile(scene.mediaFile)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${scale}) translateX(${panX}px)`,
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Layer 2: Cinematic broadcast scrim + subtle glowing ambient orb */}
      <AbsoluteFill
        style={{
          background:
            scene.kind === "card"
              ? `linear-gradient(180deg, rgba(8,13,24,0.62) 0%, rgba(8,13,24,0.22) 32%, rgba(8,13,24,0.74) 64%, rgba(8,13,24,0.95) 100%)`
              : `linear-gradient(180deg, rgba(8,13,24,0.68) 0%, rgba(8,13,24,0.62) 50%, rgba(8,13,24,0.92) 100%)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          top: -120,
          right: -120,
          width: 460,
          height: 460,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${theme.accent}36 0%, transparent 70%)`,
          transform: `translate(${Math.sin(frame / 25) * 18}px, ${Math.cos(frame / 30) * 14}px)`,
        }}
      />

      {/* Layer 3: Top Real-Time Story Progress Bar + Broadcast Header */}
      <div
        style={{
          position: "absolute",
          top: isVertical ? 54 : 28,
          left: padX,
          right: padX,
          display: "flex",
          flexDirection: "column",
          gap: isVertical ? 24 : 18,
        }}
      >
        <div style={{ display: "flex", gap: 10 }}>
          {Array.from({ length: totalScenes }).map((_, i) => {
            const fillPct =
              i < sceneIdx ? 100 : i === sceneIdx ? Math.max(isFirst && frame === 0 ? 18 : 0, currentProgress * 100) : 0;
            return (
              <div
                key={i}
                style={{
                  flex: 1,
                  height: 7,
                  borderRadius: 99,
                  background: "rgba(255,255,255,0.24)",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    width: `${fillPct}%`,
                    height: "100%",
                    borderRadius: 99,
                    background: accentGrad,
                  }}
                />
              </div>
            );
          })}
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
            {logoFile ? (
              <Img
                src={staticFile(logoFile)}
                style={{
                  width: isVertical ? 54 : 46,
                  height: isVertical ? 54 : 46,
                  borderRadius: 12,
                  boxShadow: "0 6px 18px rgba(0,0,0,0.45)",
                }}
              />
            ) : null}
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span
                style={{
                  width: 12,
                  height: 12,
                  borderRadius: "50%",
                  background: theme.accent,
                  opacity: pulse,
                  boxShadow: `0 0 14px ${theme.accent}`,
                }}
              />
              <span
                style={{
                  fontFamily: FONT_STACK,
                  fontSize: isVertical ? 30 : 25,
                  fontWeight: 800,
                  letterSpacing: 1.4,
                  color: theme.textPrimary,
                  textShadow: "0 2px 10px rgba(0,0,0,0.6)",
                }}
              >
                {brandName}
              </span>
            </div>
          </div>

          {dateLabel ? (
            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 23 : 20,
                fontWeight: 700,
                color: theme.textPrimary,
                background: "rgba(11, 18, 32, 0.72)",
                border: "1px solid rgba(255,255,255,0.2)",
                padding: "9px 22px",
                borderRadius: 999,
              }}
            >
              {dateLabel}
            </div>
          ) : null}
        </div>
      </div>

      {/* Layer 4: Foreground Animated Motion Graphics by Scene Kind */}
      {scene.kind === "intro" && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            padding: `0 ${padX}px`,
            paddingBottom: isVertical ? 160 : 40,
            textAlign: "center",
          }}
        >
          {logoFile ? (
            <Img
              src={staticFile(logoFile)}
              style={{
                width: isVertical ? 148 : 116,
                height: isVertical ? 148 : 116,
                borderRadius: 28,
                boxShadow: "0 24px 60px rgba(0,0,0,0.55)",
                marginBottom: 30,
              }}
            />
          ) : null}

          {scene.badge ? (
            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 27 : 22,
                fontWeight: 800,
                letterSpacing: 1.6,
                color: "#FFFFFF",
                background: accentGrad,
                padding: "11px 30px",
                borderRadius: 999,
                boxShadow: `0 12px 30px ${theme.accent}55`,
                marginBottom: 28,
              }}
            >
              {scene.badge}
            </div>
          ) : null}

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 76 : 64,
              fontWeight: 900,
              color: theme.textPrimary,
              lineHeight: 1.08,
              textShadow: "0 8px 28px rgba(0,0,0,0.7)",
            }}
          >
            {scene.title}
          </div>

          <div
            style={{
              width: dividerWidth,
              height: 6,
              borderRadius: 99,
              background: accentGrad,
              margin: "24px 0",
            }}
          />

          {/* Big clickable Cover Hook on Frame 0 / Intro */}
          {coverHook ? (
            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 44 : 34,
                fontWeight: 800,
                color: "#FBBF24",
                maxWidth: 880,
                lineHeight: 1.25,
                marginBottom: 16,
                textShadow: "0 4px 18px rgba(0,0,0,0.8)",
              }}
            >
              {coverHook}
            </div>
          ) : null}

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 34 : 28,
              fontWeight: 500,
              color: theme.textSecondary,
              maxWidth: 840,
              lineHeight: 1.35,
              opacity: bodySpring,
            }}
          >
            {scene.body}
          </div>
        </div>
      )}

      {scene.kind === "outro" && (
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            padding: `0 ${padX}px`,
            paddingBottom: isVertical ? 160 : 40,
            textAlign: "center",
          }}
        >
          {logoFile ? (
            <Img
              src={staticFile(logoFile)}
              style={{
                width: isVertical ? 140 : 112,
                height: isVertical ? 140 : 112,
                borderRadius: 28,
                marginBottom: 32,
                boxShadow: "0 22px 54px rgba(0,0,0,0.55)",
                transform: `scale(${interpolate(cardSpring, [0, 1], [0.72, 1])})`,
                opacity: cardSpring,
              }}
            />
          ) : null}

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 64 : 54,
              fontWeight: 900,
              color: theme.textPrimary,
              marginBottom: 20,
              transform: `translateY(${interpolate(titleSpring, [0, 1], [24, 0])}px)`,
              opacity: titleSpring,
            }}
          >
            {scene.title}
          </div>

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 34 : 27,
              color: theme.textSecondary,
              maxWidth: 840,
              lineHeight: 1.4,
              marginBottom: 40,
              opacity: bodySpring,
            }}
          >
            {scene.body}
          </div>

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 31 : 25,
              fontWeight: 800,
              color: "#FFFFFF",
              background: accentGrad,
              padding: "18px 40px",
              borderRadius: 999,
              boxShadow: `0 16px 40px ${theme.accent}66`,
              transform: `scale(${1 + 0.025 * Math.sin((frame / fps) * Math.PI * 2)})`,
            }}
          >
            {scene.source || website}
          </div>
        </div>
      )}

      {scene.kind === "card" && (
        <div
          style={{
            position: "absolute",
            left: padX,
            right: isVertical ? 104 : padX,
            bottom: isVertical ? 470 : 185,
            transform: `translateY(${interpolate(cardSpring, [0, 1], [70, 0])}px) scale(${interpolate(cardSpring, [0, 1], [0.96, 1])})`,
            opacity: cardSpring,
          }}
        >
          <div
            style={{
              position: "relative",
              background: "linear-gradient(160deg, rgba(14, 22, 42, 0.88), rgba(8, 13, 25, 0.91))",
              border: "1px solid rgba(255, 255, 255, 0.18)",
              borderRadius: 34,
              padding: isVertical ? "40px 40px 38px 50px" : "34px 40px 32px 48px",
              boxShadow: "0 20px 50px rgba(0, 0, 0, 0.55)",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                position: "absolute",
                left: 0,
                top: 26,
                bottom: 26,
                width: 11,
                borderRadius: "0 8px 8px 0",
                background: accentVertGrad,
                transformOrigin: "top center",
                transform: `scaleY(${badgeSpring})`,
              }}
            />

            {scene.badge ? (
              <div
                style={{
                  display: "inline-block",
                  fontFamily: FONT_STACK,
                  fontSize: isVertical ? 24 : 20,
                  fontWeight: 800,
                  letterSpacing: 1.3,
                  color: "#FFFFFF",
                  background: accentGrad,
                  padding: "9px 24px",
                  borderRadius: 999,
                  marginBottom: 22,
                  transform: `translateX(${interpolate(badgeSpring, [0, 1], [-20, 0])}px)`,
                  opacity: badgeSpring,
                }}
              >
                {scene.badge}
              </div>
            ) : null}

            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 50 : 42,
                fontWeight: 900,
                lineHeight: 1.18,
                color: theme.textPrimary,
                textShadow: "0 3px 12px rgba(0,0,0,0.45)",
                transform: `translateY(${interpolate(titleSpring, [0, 1], [20, 0])}px)`,
                opacity: titleSpring,
              }}
            >
              {scene.title}
            </div>

            <div
              style={{
                width: dividerWidth,
                height: 5,
                borderRadius: 99,
                background: `linear-gradient(90deg, ${theme.accentSecondary}, transparent)`,
                margin: "20px 0",
              }}
            />

            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 33 : 27,
                fontWeight: 500,
                lineHeight: 1.42,
                color: theme.textSecondary,
                transform: `translateY(${interpolate(bodySpring, [0, 1], [14, 0])}px)`,
                opacity: bodySpring,
              }}
            >
              {scene.body}
            </div>

            {scene.source ? (
              <div
                style={{
                  marginTop: 22,
                  fontFamily: FONT_STACK,
                  fontSize: isVertical ? 23 : 20,
                  fontWeight: 700,
                  color: theme.accentSecondary,
                  opacity: bodySpring,
                }}
              >
                {scene.source}
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* Layer 5: Optional word-by-word karaoke subtitles in platform-safe zone */}
      {showSubtitles ? (
        <KaraokeSubtitles
          chunks={scene.subtitles}
          fps={fps}
          accentColor={theme.accent}
          isVertical={isVertical}
        />
      ) : null}

      {/* Layer 6: Synchronized Scene Audio */}
      {scene.audioFile ? <Audio src={staticFile(scene.audioFile)} /> : null}
    </AbsoluteFill>
  );
};

export const HessenReel: React.FC<ReelProps> = (props) => {
  const showSubs = props.showSubtitles !== false;
  let cursor = 0;
  return (
    <AbsoluteFill style={{ backgroundColor: props.theme.bgTop }}>
      {props.scenes.map((scene, idx) => {
        const from = cursor;
        cursor += scene.durationFrames;
        return (
          <Sequence
            key={idx}
            from={from}
            durationInFrames={scene.durationFrames}
            name={`${idx + 1}-${scene.kind}`}
          >
            <SceneView
              scene={scene}
              sceneIdx={idx}
              totalScenes={props.scenes.length}
              brandName={props.brandName}
              dateLabel={props.dateLabel}
              website={props.website}
              logoFile={props.logoFile}
              coverHook={props.coverHook}
              showSubtitles={showSubs}
              theme={props.theme}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

/** High-CTR standalone Thumbnail / Cover still composition */
export const ReelCover: React.FC<ReelProps> = (props) => {
  const { width, height } = useVideoConfig();
  const isVertical = height > width;
  const theme = props.theme;
  const accentGrad = `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`;
  const introScene = props.scenes[0];
  const firstStory = props.scenes.find((s) => s.kind === "card") || introScene;
  const bgFile = firstStory?.mediaFile || introScene?.mediaFile || "";
  const hook = props.coverHook || firstStory?.title || props.brandName;
  const padX = isVertical ? 64 : 90;

  return (
    <AbsoluteFill style={{ background: `linear-gradient(165deg, ${theme.bgTop}, ${theme.bgBottom})` }}>
      {bgFile ? (
        <AbsoluteFill>
          <Img
            src={staticFile(bgFile)}
            style={{ width: "100%", height: "100%", objectFit: "cover", transform: "scale(1.06)" }}
          />
        </AbsoluteFill>
      ) : null}

      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(6,10,20,0.58) 0%, rgba(6,10,20,0.45) 38%, rgba(6,10,20,0.92) 78%, rgba(6,10,20,0.97) 100%)",
        }}
      />

      {/* Top brand bar */}
      <div
        style={{
          position: "absolute",
          top: isVertical ? 82 : 52,
          left: padX,
          right: padX,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 18 }}>
          {props.logoFile ? (
            <Img
              src={staticFile(props.logoFile)}
              style={{ width: 64, height: 64, borderRadius: 14, boxShadow: "0 8px 24px rgba(0,0,0,0.5)" }}
            />
          ) : null}
          <span
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 34 : 30,
              fontWeight: 900,
              letterSpacing: 1.5,
              color: "#FFFFFF",
              textShadow: "0 4px 16px rgba(0,0,0,0.7)",
            }}
          >
            {props.brandName}
          </span>
        </div>
        {props.dateLabel ? (
          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: 26,
              fontWeight: 800,
              color: "#FFFFFF",
              background: accentGrad,
              padding: "10px 26px",
              borderRadius: 999,
            }}
          >
            {props.dateLabel}
          </div>
        ) : null}
      </div>

      {/* Center/Lower High-Contrast Clickable Cover Headline */}
      <div
        style={{
          position: "absolute",
          left: padX,
          right: padX,
          bottom: isVertical ? 320 : 120,
          display: "flex",
          flexDirection: "column",
          gap: 28,
        }}
      >
        {firstStory?.badge ? (
          <div
            style={{
              alignSelf: "flex-start",
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 30 : 26,
              fontWeight: 900,
              letterSpacing: 1.5,
              color: "#FFFFFF",
              background: accentGrad,
              padding: "12px 30px",
              borderRadius: 999,
              boxShadow: `0 12px 34px ${theme.accent}66`,
            }}
          >
            {firstStory.badge}
          </div>
        ) : null}

        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: isVertical ? 82 : 70,
            fontWeight: 900,
            lineHeight: 1.1,
            color: "#FFFFFF",
            textShadow: "0 8px 30px rgba(0,0,0,0.85)",
          }}
        >
          {hook}
        </div>

        <div
          style={{
            width: 180,
            height: 8,
            borderRadius: 99,
            background: accentGrad,
          }}
        />

        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: isVertical ? 38 : 30,
            fontWeight: 700,
            color: "#FBBF24",
            textShadow: "0 4px 14px rgba(0,0,0,0.75)",
          }}
        >
          {introScene?.body || props.website}
        </div>
      </div>
    </AbsoluteFill>
  );
};
