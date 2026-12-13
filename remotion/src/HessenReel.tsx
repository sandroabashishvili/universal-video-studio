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
import {
  FONT_STACK,
  IntroHookLayout,
  KaraokeSubtitles,
  MONO_STACK,
  StoryCardLayout,
  computeTransitionStyle,
  resolveSceneTransition,
} from "./layouts";
import type {
  LayoutVariant,
  ReelProps,
  RemotionScene,
  SubtitleStyle,
  ThemeProps,
  TransitionStyle,
} from "./types";

const SceneView: React.FC<{
  scene: RemotionScene;
  sceneIdx: number;
  totalScenes: number;
  brandName: string;
  dateLabel: string;
  website: string;
  logoFile: string;
  coverHook: string;
  layoutVariant: LayoutVariant;
  subtitleStyle: SubtitleStyle;
  transitionStyle: TransitionStyle;
  storyCounterPrefix: string;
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
  layoutVariant,
  subtitleStyle,
  transitionStyle,
  storyCounterPrefix,
  showSubtitles,
  theme,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isVertical = height > width;
  const dur = Math.max(scene.durationFrames, 1);

  const activeTransition = resolveSceneTransition(transitionStyle, sceneIdx);
  const transitionCss = computeTransitionStyle(activeTransition, frame, dur, sceneIdx, totalScenes);

  // Continuous silky Ken Burns zoom + gentle drift (varied direction per scene)
  const scale =
    scene.zoomDirection === "out"
      ? interpolate(frame, [0, dur], [1.14, 1.02], { extrapolateRight: "clamp" })
      : interpolate(frame, [0, dur], [1.02, 1.14], { extrapolateRight: "clamp" });
  const panX =
    sceneIdx % 2 === 0
      ? interpolate(frame, [0, dur], [-16, 16], { extrapolateRight: "clamp" })
      : interpolate(frame, [0, dur], [16, -16], { extrapolateRight: "clamp" });

  // On Scene 0 (Intro), keep Frame 0 immediately legible and bold for platform thumbnails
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
    ? interpolate(frame, [0, 12], [0.88, 1], { extrapolateRight: "clamp" })
    : spring({
        frame: Math.max(0, frame - 16),
        fps,
        config: { damping: 17, stiffness: 140, mass: 0.85 },
      });
  const dividerWidth = isFirst
    ? interpolate(frame, [0, 18], [110, 195], { extrapolateRight: "clamp" })
    : interpolate(
        spring({ frame: Math.max(0, frame - 14), fps, config: { damping: 18, stiffness: 120 } }),
        [0, 1],
        [0, 136]
      );

  const pulse = 0.55 + 0.45 * Math.sin((frame / fps) * Math.PI * 2.2);
  const currentProgress = Math.min(1, Math.max(0, frame / dur));

  const padX = isVertical ? 58 : 84;
  const accentGrad = `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`;
  const isSplitCard = scene.kind === "card" && layoutVariant === "split_editorial";
  const isTerminal = layoutVariant === "terminal_pulse";

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(165deg, ${theme.bgTop}, ${theme.bgBottom})`,
        overflow: "hidden",
        ...transitionCss,
      }}
    >
      {/* Layer 1: Full-bleed animated AI background (split_editorial cards draw their own crisp top half) */}
      {scene.mediaFile && !isSplitCard ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={staticFile(scene.mediaFile)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${scale}) translateX(${panX}px)`,
              filter:
                scene.kind === "outro"
                  ? "brightness(0.68) saturate(0.75)"
                  : scene.kind === "intro"
                  ? "brightness(0.92) saturate(1.06)"
                  : undefined,
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Layer 2: Cinematic scrim + optional terminal tech grid */}
      {!isSplitCard ? (
        <AbsoluteFill
          style={{
            background:
              scene.kind === "card" && layoutVariant === "headline_kinetic"
                ? "linear-gradient(180deg, rgba(6,10,20,0.58) 0%, rgba(6,10,20,0.16) 28%, rgba(6,10,20,0.68) 54%, rgba(6,10,20,0.96) 100%)"
                : scene.kind === "card"
                ? "linear-gradient(180deg, rgba(8,13,24,0.62) 0%, rgba(8,13,24,0.20) 32%, rgba(8,13,24,0.74) 64%, rgba(8,13,24,0.95) 100%)"
                : scene.kind === "intro"
                ? "linear-gradient(180deg, rgba(6,10,20,0.64) 0%, rgba(6,10,20,0.22) 34%, rgba(6,10,20,0.82) 66%, rgba(6,10,20,0.96) 100%)"
                : "linear-gradient(180deg, rgba(8,13,24,0.72) 0%, rgba(10,17,32,0.62) 48%, rgba(8,13,24,0.92) 100%)",
          }}
        />
      ) : null}

      {isTerminal ? (
        <AbsoluteFill
          style={{
            backgroundImage: `linear-gradient(${theme.accent}12 1px, transparent 1px), linear-gradient(90deg, ${theme.accent}12 1px, transparent 1px)`,
            backgroundSize: "48px 48px",
            pointerEvents: "none",
          }}
        />
      ) : (
        <div
          style={{
            position: "absolute",
            top: -140,
            right: -140,
            width: 420,
            height: 420,
            borderRadius: "50%",
            background: `radial-gradient(circle, ${theme.accentSecondary}1A 0%, transparent 70%)`,
            transform: `translate(${Math.sin(frame / 25) * 14}px, ${Math.cos(frame / 30) * 10}px)`,
            pointerEvents: "none",
          }}
        />
      )}

      {/* Layer 4 (Cards & Intro & Outro): drawn BEFORE top bar so top bar always stays crisp above split panels */}
      {scene.kind === "intro" && (
        <IntroHookLayout
          scene={scene}
          brandName={brandName}
          dateLabel={dateLabel}
          logoFile={logoFile}
          coverHook={coverHook}
          layoutVariant={layoutVariant}
          isVertical={isVertical}
          padX={padX}
          theme={theme}
          dividerWidth={dividerWidth}
          bodySpring={bodySpring}
        />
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
            paddingBottom: isVertical ? 340 : 40,
            textAlign: "center",
          }}
        >
          {logoFile ? (
            <Img
              src={staticFile(logoFile)}
              style={{
                width: isVertical ? 128 : 104,
                height: isVertical ? 128 : 104,
                borderRadius: 26,
                marginBottom: 30,
                boxShadow: "0 20px 50px rgba(0,0,0,0.5)",
                transform: `scale(${interpolate(cardSpring, [0, 1], [0.82, 1])})`,
                opacity: cardSpring,
              }}
            />
          ) : null}

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 60 : 50,
              fontWeight: 900,
              color: theme.textPrimary,
              marginBottom: 18,
              transform: `translateY(${interpolate(titleSpring, [0, 1], [20, 0])}px)`,
              opacity: titleSpring,
            }}
          >
            {scene.title}
          </div>

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 32 : 26,
              color: theme.textSecondary,
              maxWidth: 820,
              lineHeight: 1.4,
              marginBottom: 38,
              opacity: bodySpring,
            }}
          >
            {scene.body}
          </div>

          <div
            style={{
              fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
              fontSize: isVertical ? 28 : 23,
              fontWeight: 700,
              color: theme.textPrimary,
              background: "rgba(15, 23, 42, 0.88)",
              border: `2px solid ${theme.accentSecondary}AA`,
              padding: "16px 38px",
              borderRadius: isTerminal ? 12 : 999,
              boxShadow: "0 14px 36px rgba(0,0,0,0.45)",
              transform: `scale(${1 + 0.015 * Math.sin((frame / fps) * Math.PI * 1.6)})`,
            }}
          >
            {scene.source || website}
          </div>
        </div>
      )}

      {scene.kind === "card" && (
        <StoryCardLayout
          scene={scene}
          layoutVariant={layoutVariant}
          storyCounterPrefix={storyCounterPrefix}
          isVertical={isVertical}
          padX={padX}
          theme={theme}
          cardSpring={cardSpring}
          badgeSpring={badgeSpring}
          titleSpring={titleSpring}
          bodySpring={bodySpring}
          dividerWidth={dividerWidth}
          frame={frame}
          fps={fps}
          scale={scale}
          panX={panX}
        />
      )}

      {/* Layer 3: Top Real-Time Story Progress Bar + Compact Broadcast Header */}
      <div
        style={{
          position: "absolute",
          top: isVertical ? 54 : 28,
          left: padX,
          right: padX,
          display: "flex",
          flexDirection: "column",
          gap: isVertical ? 22 : 16,
          pointerEvents: "none",
        }}
      >
        <div style={{ display: "flex", gap: 10 }}>
          {Array.from({ length: totalScenes }).map((_, i) => {
            const fillPct =
              i < sceneIdx
                ? 100
                : i === sceneIdx
                ? Math.max(isFirst && frame === 0 ? 18 : 0, currentProgress * 100)
                : 0;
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

        {scene.kind === "card" ? (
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
                    width: isVertical ? 52 : 44,
                    height: isVertical ? 52 : 44,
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
                    fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
                    fontSize: isVertical ? 29 : 24,
                    fontWeight: 800,
                    letterSpacing: 1.4,
                    color: theme.textPrimary,
                    textShadow: "0 2px 10px rgba(0,0,0,0.75)",
                  }}
                >
                  {brandName}
                </span>
              </div>
            </div>

            {dateLabel ? (
              <div
                style={{
                  fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
                  fontSize: isVertical ? 22 : 19,
                  fontWeight: 700,
                  color: theme.textPrimary,
                  background: "rgba(11, 18, 32, 0.74)",
                  border: "1px solid rgba(255,255,255,0.22)",
                  padding: "8px 20px",
                  borderRadius: isTerminal ? 10 : 999,
                }}
              >
                {dateLabel}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>

      {/* Layer 5: Word-by-word karaoke subtitles in platform-safe zone */}
      {showSubtitles ? (
        <KaraokeSubtitles
          chunks={scene.subtitles}
          fps={fps}
          accentColor={theme.accent}
          accentSecondary={theme.accentSecondary}
          isVertical={isVertical}
          styleVariant={subtitleStyle}
          layoutVariant={layoutVariant}
        />
      ) : null}

      {/* Layer 6: Synchronized Scene Audio */}
      {scene.audioFile ? <Audio src={staticFile(scene.audioFile)} /> : null}
    </AbsoluteFill>
  );
};

export const HessenReel: React.FC<ReelProps> = (props) => {
  const showSubs = props.showSubtitles !== false;
  const layoutVariant: LayoutVariant = props.layoutVariant ?? "broadcast_card";
  const subtitleStyle: SubtitleStyle = props.subtitleStyle ?? "pill";
  const transitionStyle: TransitionStyle = props.transitionStyle ?? "crossfade";
  const storyCounterPrefix = props.storyCounterPrefix ?? "STORY";
  const firstStory = props.scenes.find((s) => s.kind === "card");
  const coverHook = props.coverHook || firstStory?.title || props.brandName;

  const totalFrames = Math.max(
    1,
    props.scenes.reduce((acc, s) => acc + Math.max(s.durationFrames, 1), 0)
  );
  const baseMusicVol = props.musicVolume ?? 0.07;
  const fadeInFrames = Math.round(props.fps * 1.0);
  const fadeOutFrames = Math.round(props.fps * 1.8);

  const totalCardCount = props.scenes.filter((s) => s.kind === "card").length;
  let cardCounter = 0;
  let cursor = 0;

  return (
    <AbsoluteFill style={{ backgroundColor: props.theme.bgTop }}>
      {props.musicFile ? (
        <Audio
          src={staticFile(props.musicFile)}
          loop
          volume={(f) => {
            const inGain = interpolate(f, [0, fadeInFrames], [0, 1], {
              extrapolateLeft: "clamp",
              extrapolateRight: "clamp",
            });
            const outGain = interpolate(
              f,
              [Math.max(0, totalFrames - fadeOutFrames), totalFrames],
              [1, 0],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
            );
            return baseMusicVol * Math.min(inGain, outGain);
          }}
        />
      ) : null}
      {props.scenes.map((scene, idx) => {
        const from = cursor;
        cursor += scene.durationFrames;
        const enrichedScene: RemotionScene =
          scene.kind === "card"
            ? {
                ...scene,
                storyIndex: scene.storyIndex ?? ++cardCounter,
                totalStories: scene.totalStories ?? totalCardCount,
              }
            : scene;
        return (
          <Sequence
            key={idx}
            from={from}
            durationInFrames={scene.durationFrames}
            name={`${idx + 1}-${scene.kind}`}
          >
            <SceneView
              scene={enrichedScene}
              sceneIdx={idx}
              totalScenes={props.scenes.length}
              brandName={props.brandName}
              dateLabel={props.dateLabel}
              website={props.website}
              logoFile={props.logoFile}
              coverHook={coverHook}
              layoutVariant={layoutVariant}
              subtitleStyle={subtitleStyle}
              transitionStyle={transitionStyle}
              storyCounterPrefix={storyCounterPrefix}
              showSubtitles={showSubs}
              theme={props.theme}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

/** High-CTR standalone Thumbnail / Cover still composition matched to layoutVariant */
export const ReelCover: React.FC<ReelProps> = (props) => {
  const { width, height } = useVideoConfig();
  const isVertical = height > width;
  const theme = props.theme;
  const layoutVariant: LayoutVariant = props.layoutVariant ?? "broadcast_card";
  const isTerminal = layoutVariant === "terminal_pulse";
  const isSplit = layoutVariant === "split_editorial";
  const accentGrad = `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`;
  const introScene = props.scenes[0];
  const firstStory = props.scenes.find((s) => s.kind === "card") || introScene;
  const bgFile = firstStory?.mediaFile || introScene?.mediaFile || "";
  const hook = props.coverHook || firstStory?.title || props.brandName;
  const padX = isVertical ? 64 : 90;

  return (
    <AbsoluteFill style={{ background: `linear-gradient(165deg, ${theme.bgTop}, ${theme.bgBottom})` }}>
      {bgFile ? (
        <AbsoluteFill style={isSplit ? { bottom: isVertical ? 760 : 320 } : undefined}>
          <Img
            src={staticFile(bgFile)}
            style={{ width: "100%", height: "100%", objectFit: "cover", transform: "scale(1.06)" }}
          />
        </AbsoluteFill>
      ) : null}

      <AbsoluteFill
        style={{
          background: isSplit
            ? "linear-gradient(180deg, rgba(6,10,20,0.58) 0%, rgba(6,10,20,0.14) 36%, rgba(6,10,20,0.92) 60%, rgba(6,10,20,1) 66%)"
            : "linear-gradient(180deg, rgba(6,10,20,0.58) 0%, rgba(6,10,20,0.40) 36%, rgba(6,10,20,0.92) 78%, rgba(6,10,20,0.97) 100%)",
        }}
      />

      {isTerminal ? (
        <AbsoluteFill
          style={{
            backgroundImage: `linear-gradient(${theme.accent}18 1px, transparent 1px), linear-gradient(90deg, ${theme.accent}18 1px, transparent 1px)`,
            backgroundSize: "48px 48px",
          }}
        />
      ) : null}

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
              fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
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
              fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
              fontSize: 26,
              fontWeight: 800,
              color: "#FFFFFF",
              background: accentGrad,
              padding: "10px 26px",
              borderRadius: isTerminal ? 10 : 999,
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
          bottom: isVertical ? 300 : 110,
          display: "flex",
          flexDirection: "column",
          gap: 26,
          background: isTerminal ? "rgba(5, 10, 20, 0.86)" : "transparent",
          border: isTerminal ? `2px solid ${theme.accent}AA` : "none",
          borderLeft: isSplit ? `10px solid ${theme.accent}` : undefined,
          borderRadius: isTerminal ? 20 : 0,
          padding: isTerminal ? "36px 40px" : isSplit ? "0 0 0 28px" : 0,
        }}
      >
        {firstStory?.badge ? (
          <div
            style={{
              alignSelf: "flex-start",
              fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
              fontSize: isVertical ? 30 : 26,
              fontWeight: 900,
              letterSpacing: 1.5,
              color: "#FFFFFF",
              background: accentGrad,
              padding: "12px 30px",
              borderRadius: isTerminal ? 10 : 999,
              boxShadow: `0 12px 34px ${theme.accent}66`,
            }}
          >
            {firstStory.badge}
          </div>
        ) : null}

        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: isVertical ? 80 : 68,
            fontWeight: 900,
            lineHeight: 1.08,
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
      </div>
    </AbsoluteFill>
  );
};
