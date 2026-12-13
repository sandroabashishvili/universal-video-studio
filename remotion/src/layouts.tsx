import React from "react";
import { Img, interpolate, spring, staticFile, useCurrentFrame } from "remotion";
import type {
  LayoutVariant,
  RemotionScene,
  SubtitleChunk,
  SubtitleStyle,
  ThemeProps,
  TransitionStyle,
} from "./types";

export const FONT_STACK =
  '"DejaVu Sans", "Liberation Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';
export const MONO_STACK =
  '"DejaVu Sans Mono", "Liberation Mono", ui-monospace, SFMono-Regular, Menlo, monospace';

const TRANSITION_CYCLE: TransitionStyle[] = [
  "slide_up",
  "wipe_left",
  "zoom_punch",
  "crossfade",
];

export function resolveSceneTransition(
  base: TransitionStyle | undefined,
  sceneIdx: number
): TransitionStyle {
  if (sceneIdx === 0) return "crossfade";
  if (base && base !== "crossfade") {
    const startIdx = TRANSITION_CYCLE.indexOf(base);
    return TRANSITION_CYCLE[(Math.max(0, startIdx) + sceneIdx - 1) % TRANSITION_CYCLE.length];
  }
  return TRANSITION_CYCLE[(sceneIdx - 1) % TRANSITION_CYCLE.length];
}

export function computeTransitionStyle(
  transition: TransitionStyle,
  frame: number,
  dur: number,
  sceneIdx: number,
  totalScenes: number
): React.CSSProperties {
  if (sceneIdx === 0) {
    const outOp = interpolate(frame, [Math.max(1, dur - 8), dur], [1, 0.2], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    });
    return { opacity: totalScenes > 1 ? outOp : 1 };
  }

  const inProgress = interpolate(frame, [0, 10], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const outOp =
    sceneIdx === totalScenes - 1
      ? interpolate(frame, [Math.max(1, dur - 8), dur], [1, 0.88], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        })
      : interpolate(frame, [Math.max(1, dur - 8), dur], [1, 0], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });

  const opacity = Math.min(inProgress, outOp);
  if (transition === "slide_up") {
    const ty = interpolate(inProgress, [0, 1], [64, 0]);
    return { opacity, transform: `translateY(${ty}px)` };
  }
  if (transition === "wipe_left") {
    const tx = interpolate(inProgress, [0, 1], [72, 0]);
    return { opacity, transform: `translateX(${tx}px)` };
  }
  if (transition === "zoom_punch") {
    const sc = interpolate(inProgress, [0, 1], [1.06, 1]);
    return { opacity, transform: `scale(${sc})` };
  }
  return { opacity };
}

export const KaraokeSubtitles: React.FC<{
  chunks: SubtitleChunk[];
  fps: number;
  accentColor: string;
  accentSecondary: string;
  isVertical: boolean;
  styleVariant: SubtitleStyle;
  layoutVariant: LayoutVariant;
}> = ({ chunks, fps, accentColor, accentSecondary, isVertical, styleVariant, layoutVariant }) => {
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

  // Safe zone: bottom >= 490px on 9:16 stays cleanly above Shorts / Reels UI overlays
  const bottomPos = isVertical
    ? layoutVariant === "split_editorial"
      ? 470
      : 500
    : 52;

  const isKinetic = styleVariant === "kinetic";

  return (
    <div
      style={{
        position: "absolute",
        left: isVertical ? 54 : 120,
        right: isVertical ? 132 : 120,
        bottom: bottomPos,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <div
        style={{
          background: isKinetic ? "transparent" : "rgba(7, 11, 20, 0.88)",
          border: isKinetic ? "none" : "1px solid rgba(255, 255, 255, 0.16)",
          boxShadow: isKinetic ? "none" : "0 16px 40px rgba(0, 0, 0, 0.55)",
          borderRadius: isKinetic ? 0 : 22,
          padding: isKinetic ? "4px 10px" : isVertical ? "15px 26px" : "14px 26px",
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: isKinetic ? "10px 18px" : "12px 24px",
          transform: `translateY(${interpolate(pop, [0, 1], [14, 0])}px) scale(${interpolate(pop, [0, 1], [0.95, 1])})`,
          opacity: interpolate(pop, [0, 1], [0, 1]),
        }}
      >
        {active.words.map((w, i) => {
          const isCurrent = sec >= w.startSec - 0.03 && sec <= w.endSec + 0.08;
          const isPast = sec > w.endSec + 0.08;
          if (isKinetic) {
            return (
              <span
                key={`${i}-${w.word}`}
                style={{
                  fontFamily: FONT_STACK,
                  fontSize: isVertical ? 46 : 38,
                  fontWeight: 900,
                  lineHeight: 1.15,
                  padding: isCurrent ? "4px 14px" : "4px 4px",
                  borderRadius: 12,
                  background: isCurrent ? accentColor : "transparent",
                  color: isCurrent ? "#FFFFFF" : isPast ? "#F8FAFC" : "#E2E8F0",
                  textShadow: isCurrent
                    ? "0 3px 10px rgba(0,0,0,0.45)"
                    : "0 4px 12px rgba(0,0,0,0.95), 0 0 6px rgba(0,0,0,0.95)",
                  transform: isCurrent ? "scale(1.06)" : "scale(1.0)",
                  display: "inline-block",
                }}
              >
                {w.word}
              </span>
            );
          }

          return (
            <span
              key={`${i}-${w.word}`}
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 41 : 35,
                fontWeight: 800,
                lineHeight: 1.2,
                padding: "0 2px",
                color: isCurrent ? accentSecondary : isPast ? "#F8FAFC" : "#CBD5E1",
                textShadow: isCurrent
                  ? `0 0 22px ${accentColor}88, 0 2px 6px rgba(0,0,0,0.8)`
                  : "0 2px 6px rgba(0,0,0,0.7)",
                transform: isCurrent ? "scale(1.03)" : "scale(1.0)",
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

export interface CardLayoutProps {
  scene: RemotionScene;
  layoutVariant: LayoutVariant;
  storyCounterPrefix: string;
  isVertical: boolean;
  padX: number;
  theme: ThemeProps;
  cardSpring: number;
  badgeSpring: number;
  titleSpring: number;
  bodySpring: number;
  dividerWidth: number;
  frame: number;
  fps: number;
  scale: number;
  panX: number;
}

export const StoryCardLayout: React.FC<CardLayoutProps> = ({
  scene,
  layoutVariant,
  storyCounterPrefix,
  isVertical,
  padX,
  theme,
  cardSpring,
  badgeSpring,
  titleSpring,
  bodySpring,
  dividerWidth,
  frame,
  fps,
  scale,
  panX,
}) => {
  const accentGrad = `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`;
  const accentVertGrad = `linear-gradient(180deg, ${theme.accent}, ${theme.accentSecondary})`;
  const counterLabel =
    scene.storyIndex && scene.totalStories
      ? `${storyCounterPrefix} ${scene.storyIndex}/${scene.totalStories}`
      : "";

  // LAYOUT B: Split Editorial — crisp top framed visual + bold magazine lower panel
  if (layoutVariant === "split_editorial") {
    const splitTopPx = isVertical ? 890 : 510;
    return (
      <>
        {/* Clean un-obscured top visual frame */}
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            right: 0,
            height: splitTopPx,
            overflow: "hidden",
          }}
        >
          {scene.mediaFile ? (
            <Img
              src={staticFile(scene.mediaFile)}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                transform: `scale(${scale}) translateX(${panX}px)`,
              }}
            />
          ) : null}
          <div
            style={{
              position: "absolute",
              inset: 0,
              background:
                "linear-gradient(180deg, rgba(8,13,24,0.68) 0%, rgba(8,13,24,0.12) 28%, rgba(8,13,24,0.08) 76%, rgba(8,13,24,0.88) 100%)",
            }}
          />
        </div>

        {/* Solid high-contrast lower editorial panel */}
        <div
          style={{
            position: "absolute",
            top: splitTopPx - 28,
            left: 0,
            right: 0,
            bottom: 0,
            background: `linear-gradient(180deg, ${theme.bgTop} 0%, ${theme.bgBottom} 100%)`,
            borderTop: `6px solid ${theme.accent}`,
            borderRadius: "34px 34px 0 0",
            padding: isVertical ? `36px 128px 0 ${padX}px` : `28px ${padX}px 0 ${padX}px`,
            boxShadow: "0 -18px 46px rgba(0,0,0,0.65)",
            transform: `translateY(${interpolate(cardSpring, [0, 1], [54, 0])}px)`,
            opacity: cardSpring,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 18, flexWrap: "wrap" }}>
            {counterLabel ? (
              <span
                style={{
                  fontFamily: MONO_STACK,
                  fontSize: isVertical ? 22 : 18,
                  fontWeight: 800,
                  color: "#090E1A",
                  background: theme.accentSecondary,
                  padding: "7px 16px",
                  borderRadius: 10,
                }}
              >
                {counterLabel}
              </span>
            ) : null}
            {scene.badge ? (
              <span
                style={{
                  fontFamily: FONT_STACK,
                  fontSize: isVertical ? 23 : 19,
                  fontWeight: 800,
                  letterSpacing: 1.2,
                  color: "#FFFFFF",
                  background: "rgba(255,255,255,0.12)",
                  border: `1.5px solid ${theme.accent}AA`,
                  padding: "7px 20px",
                  borderRadius: 10,
                }}
              >
                {scene.badge}
              </span>
            ) : null}
          </div>

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 48 : 38,
              fontWeight: 900,
              lineHeight: 1.15,
              color: theme.textPrimary,
              transform: `translateY(${interpolate(titleSpring, [0, 1], [18, 0])}px)`,
              opacity: titleSpring,
            }}
          >
            {scene.title}
          </div>

          <div
            style={{
              width: dividerWidth,
              height: 4,
              borderRadius: 99,
              background: accentGrad,
              margin: "18px 0",
            }}
          />

          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: isVertical ? 31 : 24,
              fontWeight: 500,
              lineHeight: 1.38,
              color: theme.textSecondary,
              opacity: bodySpring,
            }}
          >
            {scene.body}
          </div>

          {scene.source ? (
            <div
              style={{
                marginTop: 18,
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 22 : 18,
                fontWeight: 700,
                color: theme.accentSecondary,
                opacity: bodySpring,
              }}
            >
              {scene.source}
            </div>
          ) : null}
        </div>
      </>
    );
  }

  // LAYOUT C: Headline Kinetic — Full-bleed bold borderless Shorts typography (no card box)
  if (layoutVariant === "headline_kinetic") {
    return (
      <div
        style={{
          position: "absolute",
          left: padX,
          right: isVertical ? 132 : padX,
          bottom: isVertical ? 660 : 180,
          display: "flex",
          flexDirection: "column",
          gap: 18,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 14,
            flexWrap: "wrap",
            transform: `translateX(${interpolate(badgeSpring, [0, 1], [-24, 0])}px)`,
            opacity: badgeSpring,
          }}
        >
          {counterLabel ? (
            <span
              style={{
                fontFamily: MONO_STACK,
                fontSize: isVertical ? 23 : 19,
                fontWeight: 900,
                letterSpacing: 1.2,
                color: "#FFFFFF",
                background: theme.accent,
                padding: "9px 18px",
                borderRadius: 8,
                boxShadow: `0 8px 24px ${theme.accent}77`,
              }}
            >
              {counterLabel}
            </span>
          ) : null}
          {scene.badge ? (
            <span
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 24 : 20,
                fontWeight: 800,
                letterSpacing: 1.4,
                color: theme.accentSecondary,
                background: "rgba(6, 10, 20, 0.78)",
                borderLeft: `5px solid ${theme.accentSecondary}`,
                padding: "9px 20px",
                borderRadius: "0 8px 8px 0",
              }}
            >
              {scene.badge}
            </span>
          ) : null}
        </div>

        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: isVertical ? 58 : 48,
            fontWeight: 900,
            lineHeight: 1.1,
            color: "#FFFFFF",
            textShadow: "0 6px 26px rgba(0,0,0,0.92), 0 2px 6px rgba(0,0,0,0.9)",
            transform: `translateY(${interpolate(titleSpring, [0, 1], [24, 0])}px)`,
            opacity: titleSpring,
          }}
        >
          {scene.title}
        </div>

        <div
          style={{
            width: dividerWidth + 40,
            height: 6,
            borderRadius: 99,
            background: accentGrad,
            boxShadow: `0 0 18px ${theme.accent}88`,
          }}
        />

        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: isVertical ? 34 : 27,
            fontWeight: 600,
            lineHeight: 1.38,
            color: "#F1F5F9",
            background: "rgba(6, 10, 20, 0.64)",
            borderLeft: `5px solid ${theme.accent}`,
            padding: "16px 22px",
            borderRadius: "0 16px 16px 0",
            textShadow: "0 2px 8px rgba(0,0,0,0.8)",
            transform: `translateY(${interpolate(bodySpring, [0, 1], [16, 0])}px)`,
            opacity: bodySpring,
          }}
        >
          {scene.body}
          {scene.source ? (
            <div
              style={{
                marginTop: 12,
                fontSize: isVertical ? 22 : 18,
                fontWeight: 700,
                color: theme.accentSecondary,
              }}
            >
              {scene.source}
            </div>
          ) : null}
        </div>
      </div>
    );
  }

  // LAYOUT D: Terminal Pulse — Crisp data/crypto briefing terminal with subtle grid & scan line
  if (layoutVariant === "terminal_pulse") {
    const scanY = ((frame / fps) * 90) % 100;
    return (
      <div
        style={{
          position: "absolute",
          left: padX,
          right: isVertical ? 130 : padX,
          bottom: isVertical ? 660 : 180,
          transform: `translateY(${interpolate(cardSpring, [0, 1], [60, 0])}px)`,
          opacity: cardSpring,
        }}
      >
        <div
          style={{
            position: "relative",
            background: "rgba(5, 10, 20, 0.90)",
            border: `1.5px solid ${theme.accent}AA`,
            borderRadius: 16,
            overflow: "hidden",
            boxShadow: `0 22px 54px rgba(0,0,0,0.68), 0 0 28px ${theme.accent}26`,
          }}
        >
          {/* Subtle animated terminal scan shimmer */}
          <div
            style={{
              position: "absolute",
              left: 0,
              right: 0,
              top: `${scanY}%`,
              height: 2,
              background: `linear-gradient(90deg, transparent, ${theme.accentSecondary}55, transparent)`,
              pointerEvents: "none",
            }}
          />

          {/* Terminal header strip */}
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              padding: "14px 24px",
              background: "rgba(15, 23, 42, 0.95)",
              borderBottom: `1px solid ${theme.accent}55`,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span style={{ width: 11, height: 11, borderRadius: "50%", background: theme.accent }} />
              <span style={{ width: 11, height: 11, borderRadius: "50%", background: theme.accentSecondary }} />
              <span
                style={{
                  marginLeft: 8,
                  fontFamily: MONO_STACK,
                  fontSize: isVertical ? 21 : 18,
                  fontWeight: 800,
                  letterSpacing: 1.3,
                  color: theme.accentSecondary,
                }}
              >
                {counterLabel ? `${counterLabel} // ` : ""}
                {scene.badge || "LIVE FEED"}
              </span>
            </div>
            <span
              style={{
                fontFamily: MONO_STACK,
                fontSize: 18,
                fontWeight: 700,
                color: "#94A3B8",
              }}
            >
              LIVE
            </span>
          </div>

          {/* Terminal body */}
          <div style={{ padding: isVertical ? "30px 32px 30px 34px" : "24px 32px" }}>
            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 48 : 40,
                fontWeight: 900,
                lineHeight: 1.16,
                color: theme.textPrimary,
                transform: `translateY(${interpolate(titleSpring, [0, 1], [16, 0])}px)`,
                opacity: titleSpring,
              }}
            >
              {scene.title}
            </div>

            <div
              style={{
                width: dividerWidth,
                height: 3,
                background: accentGrad,
                margin: "18px 0",
              }}
            />

            <div
              style={{
                fontFamily: FONT_STACK,
                fontSize: isVertical ? 32 : 25,
                fontWeight: 500,
                lineHeight: 1.4,
                color: theme.textSecondary,
                opacity: bodySpring,
              }}
            >
              {scene.body}
            </div>

            {scene.source ? (
              <div
                style={{
                  marginTop: 20,
                  fontFamily: MONO_STACK,
                  fontSize: isVertical ? 21 : 17,
                  fontWeight: 700,
                  color: theme.accentSecondary,
                  opacity: bodySpring,
                }}
              >
                &gt; {scene.source}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    );
  }

  // LAYOUT A (Default): Broadcast Card — polished glass lower-third card with story counter
  return (
    <div
      style={{
        position: "absolute",
        left: padX,
        right: isVertical ? 130 : padX,
        bottom: isVertical ? 670 : 185,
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

        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 22, flexWrap: "wrap" }}>
          {counterLabel ? (
            <div
              style={{
                fontFamily: MONO_STACK,
                fontSize: isVertical ? 21 : 18,
                fontWeight: 800,
                color: "#090E1A",
                background: theme.accentSecondary,
                padding: "8px 16px",
                borderRadius: 999,
                opacity: badgeSpring,
              }}
            >
              {counterLabel}
            </div>
          ) : null}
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
                transform: `translateX(${interpolate(badgeSpring, [0, 1], [-20, 0])}px)`,
                opacity: badgeSpring,
              }}
            >
              {scene.badge}
            </div>
          ) : null}
        </div>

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
  );
};

export const IntroHookLayout: React.FC<{
  scene: RemotionScene;
  brandName: string;
  dateLabel: string;
  logoFile: string;
  coverHook: string;
  layoutVariant: LayoutVariant;
  isVertical: boolean;
  padX: number;
  theme: ThemeProps;
  dividerWidth: number;
  bodySpring: number;
}> = ({
  scene,
  brandName,
  dateLabel,
  logoFile,
  coverHook,
  layoutVariant,
  isVertical,
  padX,
  theme,
  dividerWidth,
  bodySpring,
}) => {
  const accentGrad = `linear-gradient(90deg, ${theme.accent}, ${theme.accentSecondary})`;
  const primaryHeadline = coverHook || scene.title;
  const isTerminal = layoutVariant === "terminal_pulse";
  const isSplit = layoutVariant === "split_editorial";

  // High-CTR Frame-0 Intro: Top compact brand pill + giant unique story hook headline in center-lower safe zone
  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: isVertical
          ? `110px ${padX}px 620px ${padX}px`
          : `68px ${padX}px 140px ${padX}px`,
      }}
    >
      {/* Top compact brand strip (keeps visual clean & shows brand without eating the whole Frame 0) */}
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16 }}>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 16,
            background: "rgba(8, 13, 24, 0.76)",
            border: "1px solid rgba(255,255,255,0.18)",
            borderRadius: 999,
            padding: "10px 24px 10px 12px",
          }}
        >
          {logoFile ? (
            <Img
              src={staticFile(logoFile)}
              style={{ width: 52, height: 52, borderRadius: "50%" }}
            />
          ) : null}
          <span
            style={{
              fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
              fontSize: isVertical ? 28 : 24,
              fontWeight: 900,
              letterSpacing: 1.4,
              color: "#FFFFFF",
            }}
          >
            {brandName}
          </span>
        </div>

        {dateLabel ? (
          <div
            style={{
              fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
              fontSize: isVertical ? 24 : 20,
              fontWeight: 800,
              color: "#FFFFFF",
              background: accentGrad,
              padding: "10px 24px",
              borderRadius: isTerminal ? 10 : 999,
              boxShadow: `0 8px 26px ${theme.accent}66`,
            }}
          >
            {dateLabel}
          </div>
        ) : null}
      </div>

      {/* Main Unique Hook Headline (Frame 0 = killer clickable thumbnail!) */}
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: isSplit ? "flex-start" : "flex-start",
          textAlign: "left",
          background: isTerminal
            ? "rgba(5, 10, 20, 0.86)"
            : isSplit
            ? "rgba(8, 13, 24, 0.82)"
            : "transparent",
          border: isTerminal
            ? `1.5px solid ${theme.accent}AA`
            : isSplit
            ? `1px solid rgba(255,255,255,0.16)`
            : "none",
          borderLeft: isSplit ? `8px solid ${theme.accent}` : undefined,
          borderRadius: isTerminal ? 18 : isSplit ? 24 : 0,
          padding: isTerminal || isSplit ? "34px 36px" : "0",
        }}
      >
        {scene.badge ? (
          <div
            style={{
              fontFamily: isTerminal ? MONO_STACK : FONT_STACK,
              fontSize: isVertical ? 24 : 20,
              fontWeight: 800,
              letterSpacing: 1.6,
              color: "#FFFFFF",
              background: accentGrad,
              padding: "9px 24px",
              borderRadius: isTerminal ? 8 : 999,
              marginBottom: 22,
              boxShadow: `0 10px 28px ${theme.accent}55`,
            }}
          >
            {scene.badge}
          </div>
        ) : null}

        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: isVertical ? 72 : 58,
            fontWeight: 900,
            color: "#FFFFFF",
            lineHeight: 1.08,
            textShadow: "0 8px 30px rgba(0,0,0,0.9)",
          }}
        >
          {primaryHeadline}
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

        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: isVertical ? 34 : 27,
            fontWeight: 700,
            color: "#E2E8F0",
            maxWidth: 860,
            lineHeight: 1.32,
            textShadow: "0 3px 16px rgba(0,0,0,0.85)",
            opacity: bodySpring,
          }}
        >
          {scene.body}
        </div>
      </div>
    </div>
  );
};
