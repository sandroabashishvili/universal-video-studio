export type LayoutVariant =
  | "broadcast_card"
  | "split_editorial"
  | "headline_kinetic"
  | "terminal_pulse";

export type SubtitleStyle = "pill" | "kinetic";

export type TransitionStyle = "crossfade" | "slide_up" | "wipe_left" | "zoom_punch";

export interface WordTiming {
  word: string;
  startSec: number;
  endSec: number;
}

export interface SubtitleChunk {
  startSec: number;
  endSec: number;
  words: WordTiming[];
}

export interface RemotionScene {
  kind: "intro" | "card" | "outro";
  badge: string;
  title: string;
  body: string;
  source: string;
  mediaFile: string; // relative path inside public/
  audioFile: string; // relative path inside public/
  durationFrames: number;
  zoomDirection: "in" | "out";
  subtitles: SubtitleChunk[];
  storyIndex?: number;
  totalStories?: number;
}

export interface ThemeProps {
  bgTop: string;
  bgBottom: string;
  accent: string;
  accentSecondary: string;
  cardBg: string;
  textPrimary: string;
  textSecondary: string;
}

export type ReelProps = {
  brandName: string;
  dateLabel: string;
  website: string;
  logoFile: string; // relative path inside public/
  coverHook?: string; // punchy 3-6 word cover headline for Thumbnail & Frame 0
  layoutVariant?: LayoutVariant;
  subtitleStyle?: SubtitleStyle;
  transitionStyle?: TransitionStyle;
  storyCounterPrefix?: string; // e.g. "STORY", "JOB", "SIGNAL"
  musicFile?: string; // optional background music track inside public/
  musicVolume?: number; // subtle background bed volume (default ~0.09)
  showSubtitles?: boolean;
  fps: number;
  width: number;
  height: number;
  theme: ThemeProps;
  scenes: RemotionScene[];
};
