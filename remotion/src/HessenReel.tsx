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

  return (
    <div
      style={{
        position: "absolute",
        left: isVertical ? 56 : 120,
        right: isVertical ? 56 : 120,
        bottom: isVertical ? 190 : 54,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          background: "rgba(7, 11, 20, 0.86)",
          border: "1px solid rgba(255, 255, 255, 0.14)",
          boxShadow: "0 16px 40px rgba(0, 0, 0, 0.55)",
          borderRadius: 22,
          padding: isVertical ? "18px 30px" : "14px 26px",
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "10px 18px",
          transform: `translateY(${interpolate(pop, [0, 1], [16, 0])}px) scale(${interpolate(pop, [0, 1], [0.94, 1])})`,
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
                fontSize: isVertical ? 44 : 36,
                fontWeight: 800,
                lineHeight: 1.2,
                color: isCurrent ? "#FBBF24" : isPast ? "#F8FAFC" : "#CBD5E1",
                textShadow: isCurrent
                  ? `0 0 24px ${accentColor}88, 0 2px 6px rgba(0,0,0,0.8)`
                  : "0 2px 6px rgba(0,0,0,0.7)",
                transform: isCurrent ? "scale(1.07)" : "scale(1.0)",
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
  theme: ThemeProps;
}> = ({
  scene,
  sceneIdx,
  totalScenes,
  brandName,
  dateLabel,
  website,
  logoFile,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isVertical = height > width;
  const dur = Math.max(scene.durationFrames, 1);

  // Smooth fade-in and fade-out at scene boundaries
  const sceneOpacity = interpolate(
    frame,
    [0, 10, Math.max(11, dur - 10), dur],
    [0, 1, 1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  // Continuous silky Ken Burns zoom + gentle drift
  const scale =
    scene.zoomDirection === "out"
      ? interpolate(frame, [0, dur], [1.13, 1.02], { extrapolateRight: "clamp" })
      : interpolate(frame, [0, dur], [1.02, 1.13], { extrapolateRight: "clamp" });
  const panX =
    sceneIdx % 2 === 0
      ? interpolate(frame, [0, dur], [-14, 14], { extrapolateRight: "clamp" })
      : interpolate(frame, [0, dur], [14, -14], { extrapolateRight: "clamp" });

  // Spring physics animations for foreground motion graphics
  const cardSpring = spring({
    frame: Math.max(0, frame - 4),
    fps,
    config: { damping: 15, stiffness: 130, mass: 0.9 },
  });
  const badgeSpring = spring({
    frame: Math.max(0, frame - 9),
    fps,
    config: { damping: 14, stiffness: 180, mass: 0.7 },
  });
  const titleSpring = spring({
    frame: Math.max(0, frame - 13),
    fps,
    config: { damping: 16, stiffness: 150, mass: 0.8 },
  });
  const bodySpring = spring({
    frame: Math.max(0, frame - 19),
    fps,
    config: { damping: 17, stiffness: 140, mass: 0.85 },
  });
  const dividerWidth = interpolate(
    spring({ frame: Math.max(0, frame - 16), fps, config: { damping: 18, stiffness: 120 } }),
    [0, 1],
    [0, 130]
  );

  // Live broadcast pulsing dot
  const pulse = 0.55 + 0.45 * Math.sin((frame / fps) * Math.PI * 2.2);

  // Real-time story progress fill for current segment
  const currentProgress = Math.min(1, Math.max(0, frame / dur));

  const padX = isVertical ? 58 : 84;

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
              ? `linear-gradient(180deg, rgba(8,13,24,0.62) 0%, rgba(8,13,24,0.22) 32%, rgba(8,13,24,0.72) 66%, rgba(8,13,24,0.94) 100%)`
              : `linear-gradient(180deg, rgba(8,13,24,0.72) 0%, rgba(8,13,24,0.68) 50%, rgba(8,13,24,0.92) 100%)`,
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
          background: `radial-gradient(circle, ${theme.accent}38 0%, transparent 70%)`,
          transform: `translate(${Math.sin(frame / 25) * 18}px, ${Math.cos(frame / 30) * 14}px)`,
        }}
      />

      {/* Layer 3: Top Real-Time Story Progress Bar + Broadcast Header */}
      <div
        style={{
          position: "absolute",
          top: isVertical ? 46 : 28,
          left: padX,
          right: padX,
          display: "flex",
          flexDirection: "column",
          gap: isVertical ? 26 : 18,
        }}
      >
        <div style={{ display: "flex", gap: 10 }}>
          {Array.from({ length: totalScenes }).map((_, i) => {
            const fillPct =
              i < sceneIdx ? 100 : i === sceneIdx ? currentProgress * 100 : 0;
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
                    background: `linear-gradient(90deg, ${theme.accent}, #FB7185)`,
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
            paddingBottom: isVertical ? 140 : 40,
            textAlign: "center",
          }}
        >
          {logoFile ? (
            <Img
              src={staticFile(logoFile)}
              style={{
                width: isVertical ? 156 : 120,
                height: isVertical ? 156 : 120,
                borderRadius: 30,
                boxShadow: "0 24px 60px rgba(0,0,0,0.55)",
                marginBottom: 34,
                transform: `scale(${interpolate(cardSpring, [0, 1], [0.65, 1])})`,
                opacity: cardSpring,
              }}
            />
          ) : null}

          {scene.badge ? (
            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 28 : 22,
                fontWeight: 800,
                letterSpacing: 1.6,
                color: "#FFFFFF",
                background: `linear-gradient(90deg, ${theme.accent}, #F43F5E)`,
                padding: "12px 30px",
                borderRadius: 999,
                boxShadow: `0 12px 30px ${theme.accent}55`,
                marginBottom: 30,
                transform: `translateY(${interpolate(badgeSpring, [0, 1], [24, 0])}px)`,
                opacity: badgeSpring,
              }}
            >
              {scene.badge}
            </div>
          ) : null}

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 78 : 66,
              fontWeight: 900,
              color: theme.textPrimary,
              lineHeight: 1.08,
              textShadow: "0 8px 28px rgba(0,0,0,0.65)",
              transform: `translateY(${interpolate(titleSpring, [0, 1], [32, 0])}px)`,
              opacity: titleSpring,
            }}
          >
            {scene.title}
          </div>

          <div
            style={{
              width: dividerWidth * 1.4,
              height: 6,
              borderRadius: 99,
              background: `linear-gradient(90deg, ${theme.accentSecondary}, ${theme.accent})`,
              margin: "26px 0",
            }}
          />

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 38 : 30,
              fontWeight: 500,
              color: theme.textSecondary,
              maxWidth: 860,
              lineHeight: 1.35,
              transform: `translateY(${interpolate(bodySpring, [0, 1], [24, 0])}px)`,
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
            paddingBottom: isVertical ? 140 : 40,
            textAlign: "center",
          }}
        >
          {logoFile ? (
            <Img
              src={staticFile(logoFile)}
              style={{
                width: isVertical ? 144 : 112,
                height: isVertical ? 144 : 112,
                borderRadius: 28,
                marginBottom: 32,
                boxShadow: "0 22px 54px rgba(0,0,0,0.55)",
                transform: `scale(${interpolate(cardSpring, [0, 1], [0.7, 1])})`,
                opacity: cardSpring,
              }}
            />
          ) : null}

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 66 : 56,
              fontWeight: 900,
              color: theme.textPrimary,
              marginBottom: 20,
              transform: `translateY(${interpolate(titleSpring, [0, 1], [28, 0])}px)`,
              opacity: titleSpring,
            }}
          >
            {scene.title}
          </div>

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 36 : 28,
              color: theme.textSecondary,
              maxWidth: 840,
              lineHeight: 1.4,
              marginBottom: 42,
              opacity: bodySpring,
            }}
          >
            {scene.body}
          </div>

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 32 : 26,
              fontWeight: 800,
              color: "#FFFFFF",
              background: `linear-gradient(90deg, ${theme.accent}, #F43F5E)`,
              padding: "18px 42px",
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
            right: padX,
            bottom: isVertical ? 410 : 185,
            transform: `translateY(${interpolate(cardSpring, [0, 1], [75, 0])}px) scale(${interpolate(cardSpring, [0, 1], [0.95, 1])})`,
            opacity: cardSpring,
          }}
        >
          <div
            style={{
              position: "relative",
              background: "linear-gradient(160deg, rgba(14, 22, 42, 0.88), rgba(8, 13, 25, 0.90))",
              border: "1px solid rgba(255, 255, 255, 0.18)",
              borderRadius: 34,
              padding: isVertical ? "42px 44px 40px 54px" : "34px 40px 32px 48px",
              boxShadow: "0 20px 50px rgba(0, 0, 0, 0.55)",
              overflow: "hidden",
            }}
          >
            {/* Animated left crimson broadcast bar */}
            <div
              style={{
                position: "absolute",
                left: 0,
                top: 26,
                bottom: 26,
                width: 11,
                borderRadius: "0 8px 8px 0",
                background: `linear-gradient(180deg, ${theme.accent}, #FB7185)`,
                transformOrigin: "top center",
                transform: `scaleY(${badgeSpring})`,
              }}
            />

            {scene.badge ? (
              <div
                style={{
                  display: "inline-block",
                  fontFamily: FONT_STACK,
                  fontSize: isVertical ? 25 : 21,
                  fontWeight: 800,
                  letterSpacing: 1.3,
                  color: "#FFFFFF",
                  background: `linear-gradient(90deg, ${theme.accent}, #F43F5E)`,
                  padding: "9px 24px",
                  borderRadius: 999,
                  marginBottom: 24,
                  transform: `translateX(${interpolate(badgeSpring, [0, 1], [-22, 0])}px)`,
                  opacity: badgeSpring,
                }}
              >
                {scene.badge}
              </div>
            ) : null}

            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 52 : 42,
                fontWeight: 900,
                lineHeight: 1.18,
                color: theme.textPrimary,
                textShadow: "0 3px 12px rgba(0,0,0,0.45)",
                transform: `translateY(${interpolate(titleSpring, [0, 1], [22, 0])}px)`,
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
                margin: "22px 0",
              }}
            />

            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 34 : 27,
                fontWeight: 500,
                lineHeight: 1.42,
                color: theme.textSecondary,
                transform: `translateY(${interpolate(bodySpring, [0, 1], [16, 0])}px)`,
                opacity: bodySpring,
              }}
            >
              {scene.body}
            </div>

            {scene.source ? (
              <div
                style={{
                  marginTop: 24,
                  fontFamily: FONT_STACK,
                  fontSize: isVertical ? 24 : 20,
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

      {/* Layer 5: Word-by-word animated karaoke subtitles */}
      <KaraokeSubtitles
        chunks={scene.subtitles}
        fps={fps}
        accentColor={theme.accent}
        isVertical={isVertical}
      />

      {/* Layer 6: Synchronized Scene Audio */}
      {scene.audioFile ? <Audio src={staticFile(scene.audioFile)} /> : null}
    </AbsoluteFill>
  );
};

export const HessenReel: React.FC<ReelProps> = (props) => {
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
              theme={props.theme}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
