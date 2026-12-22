import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { fade } from '@remotion/transitions/fade';
import { slide } from '@remotion/transitions/slide';
import { Caption } from '@remotion/captions';
import { CaptionOverlay } from './CaptionOverlay';

export interface SceneItem {
  scene_index: number;
  narration: string;
  start_sec: number;
  duration_sec: number;
  asset_kind: 'video' | 'image' | 'data_card';
  asset_rel: string;
  motion_effect: 'zoom_in' | 'zoom_out' | 'pan_right' | 'pan_left';
  card_stat: string;
  card_label: string;
  credit: string;
}

export type ShortProps = {
  total_duration_sec: number;
  audio_rel: string;
  captions: Caption[];
  hook_kicker: string;
  hook_line_1?: string;
  hook_line_2?: string;
  bottom_pill?: string;
  headline: string;
  source_label: string;
  accent_hex: string;
  thumbnail_headline: string;
  channel_handle: string;
  scenes: SceneItem[];
};

const COUNTRY_PINS = [
  { name: 'INDIA', x: 585, y: 1035, delay: 4, primary: true },
  { name: 'FRANCE', x: 175, y: 650, delay: 10, primary: false },
  { name: 'UAE', x: 235, y: 975, delay: 16, primary: false },
  { name: 'NEPAL', x: 615, y: 895, delay: 22, primary: false },
  { name: 'BHUTAN', x: 790, y: 985, delay: 28, primary: false },
  { name: 'SRI LANKA', x: 605, y: 1365, delay: 34, primary: false },
  { name: 'SINGAPORE', x: 895, y: 1360, delay: 40, primary: false },
  { name: 'MAURITIUS', x: 350, y: 1560, delay: 46, primary: false },
];

const MapPinsOverlay: React.FC<{ accentHex: string }> = ({ accentHex }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      {COUNTRY_PINS.map((pin) => {
        const pop = spring({
          frame: Math.max(0, frame - pin.delay),
          fps,
          config: { damping: 12, stiffness: 150 },
        });
        const opacity = frame >= pin.delay ? pop : 0;
        return (
          <div
            key={pin.name}
            style={{
              position: 'absolute',
              left: pin.x,
              top: pin.y,
              transform: `translate(-50%, -50%) scale(${0.7 + pop * 0.3})`,
              opacity,
              display: 'flex',
              alignItems: 'center',
              gap: 10,
              backgroundColor: pin.primary ? accentHex : 'rgba(15, 23, 42, 0.92)',
              border: `3px solid ${pin.primary ? '#FFFFFF' : accentHex}`,
              borderRadius: 999,
              padding: pin.primary ? '11px 22px' : '9px 18px',
              boxShadow: '0 8px 22px rgba(0,0,0,0.6)',
            }}
          >
            <div
              style={{
                width: 12,
                height: 12,
                borderRadius: '50%',
                backgroundColor: pin.primary ? '#FFFFFF' : accentHex,
              }}
            />
            <span
              style={{
                color: '#FFFFFF',
                fontFamily: '"Noto Sans", system-ui, sans-serif',
                fontSize: pin.primary ? 34 : 29,
                fontWeight: 800,
                letterSpacing: '0.04em',
              }}
            >
              {pin.name}
            </span>
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

const SceneVisual: React.FC<{ scene: SceneItem; accentHex: string; durationInFrames: number }> = ({
  scene,
  accentHex,
  durationInFrames,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationInFrames - 1)));
  let scale = 1.05;
  let translateX = 0;

  if (scene.motion_effect === 'zoom_in') {
    scale = interpolate(progress, [0, 1], [1.0, 1.12]);
  } else if (scene.motion_effect === 'zoom_out') {
    scale = interpolate(progress, [0, 1], [1.12, 1.0]);
  } else if (scene.motion_effect === 'pan_right') {
    scale = 1.1;
    translateX = interpolate(progress, [0, 1], [-24, 24]);
  } else {
    scale = 1.1;
    translateX = interpolate(progress, [0, 1], [24, -24]);
  }

  // Subtle 1.8s (54-frame) micro-zoom pulse for 12-parameter Shorts pacing
  scale += Math.sin(((frame % 54) / 54) * Math.PI) * 0.025;

  if (scene.asset_kind === 'data_card' || !scene.asset_rel) {
    const pop = spring({ frame, fps, config: { damping: 14, stiffness: 120 } });
    return (
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 50% 40%, ${accentHex}33 0%, #0B0F17 72%)`,
          justifyContent: 'center',
          alignItems: 'center',
          padding: '0 80px',
        }}
      >
        <div
          style={{
            transform: `scale(${interpolate(pop, [0, 1], [0.9, 1])})`,
            backgroundColor: 'rgba(17, 24, 39, 0.92)',
            border: `3px solid ${accentHex}`,
            borderRadius: 28,
            padding: '48px 36px',
            width: '100%',
            textAlign: 'center',
            boxShadow: '0 24px 60px rgba(0,0,0,0.55)',
          }}
        >
          <div
            style={{
              fontFamily: '"Noto Sans", sans-serif',
              fontSize: 96,
              fontWeight: 900,
              color: accentHex,
              lineHeight: 1.05,
              marginBottom: 20,
            }}
          >
            {scene.card_stat}
          </div>
          <div
            style={{
              fontFamily: '"Noto Sans", sans-serif',
              fontSize: 38,
              fontWeight: 600,
              color: '#F3F4F6',
              lineHeight: 1.3,
            }}
          >
            {scene.card_label}
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  return (
    <AbsoluteFill style={{ backgroundColor: '#0B0F17', overflow: 'hidden' }}>
      <div
        style={{
          width: '100%',
          height: '100%',
          transform: `scale(${scale}) translateX(${translateX}px)`,
        }}
      >
        {scene.asset_kind === 'video' ? (
          <OffthreadVideo
            src={staticFile(scene.asset_rel)}
            muted
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        ) : (
          <Img
            src={staticFile(scene.asset_rel)}
            style={{ width: '100%', height: '100%', objectFit: 'cover' }}
          />
        )}
      </div>
      <AbsoluteFill
        style={{
          background:
            'linear-gradient(180deg, rgba(8,12,20,0.28) 0%, rgba(8,12,20,0.02) 25%, rgba(8,12,20,0.06) 68%, rgba(8,12,20,0.68) 100%)',
        }}
      />
      {scene.asset_rel.includes('cartoon_04') && <MapPinsOverlay accentHex={accentHex} />}
    </AbsoluteFill>
  );
};

const HookBannerOverlay: React.FC<{ line1?: string; line2?: string }> = ({ line1, line2 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!line1 && !line2) return null;

  const hookEndFrame = Math.round(fps * 2.5);
  if (frame > hookEndFrame) return null;

  const pop = spring({ frame, fps, config: { damping: 12, stiffness: 180 } });
  const fadeOut = interpolate(frame, [hookEndFrame - 8, hookEndFrame], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const arrowBounce = Math.sin((frame / 6) * Math.PI) * 10;

  return (
    <AbsoluteFill style={{ pointerEvents: 'none', opacity: pop * fadeOut }}>
      <div
        style={{
          position: 'absolute',
          top: 165,
          left: 60,
          right: 60,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
          transform: `scale(${0.88 + pop * 0.12})`,
        }}
      >
        {line1 && (
          <div
            style={{
              fontFamily: '"Noto Sans Devanagari", "Noto Sans", system-ui, sans-serif',
              fontSize: 64,
              fontWeight: 900,
              color: '#FFD400',
              lineHeight: 1.15,
              WebkitTextStroke: '3px #000000',
              textShadow: '0 6px 18px rgba(0,0,0,0.9)',
            }}
          >
            {line1}
          </div>
        )}
        {line2 && (
          <div
            style={{
              fontFamily: '"Noto Sans Devanagari", "Noto Sans", system-ui, sans-serif',
              fontSize: 58,
              fontWeight: 900,
              color: '#FFFFFF',
              lineHeight: 1.18,
              marginTop: 4,
              WebkitTextStroke: '3px #000000',
              textShadow: '0 6px 18px rgba(0,0,0,0.9)',
            }}
          >
            {line2}
          </div>
        )}
        <svg
          width="76"
          height="90"
          viewBox="0 0 76 90"
          style={{ marginTop: 14, transform: `translateY(${arrowBounce}px)` }}
        >
          <path
            d="M38 6 L38 72 M14 50 L38 78 L62 50"
            fill="none"
            stroke="#FFFFFF"
            strokeWidth="14"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M38 6 L38 72 M14 50 L38 78 L62 50"
            fill="none"
            stroke="#EF4444"
            strokeWidth="8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>
    </AbsoluteFill>
  );
};

const SubscribeBadge: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const startFrame = Math.max(0, durationInFrames - Math.round(fps * 4));
  if (frame < startFrame) {
    return null;
  }
  const localFrame = frame - startFrame;
  const enter = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 180 },
  });
  const pulse = 1 + Math.sin((localFrame / Math.max(1, fps)) * Math.PI * 2.2) * 0.035;
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      <div
        style={{
          position: 'absolute',
          top: 226,
          left: 60,
          display: 'flex',
          alignItems: 'center',
          gap: 10,
          padding: '10px 18px 10px 14px',
          borderRadius: 999,
          backgroundColor: 'rgba(220, 38, 38, 0.94)',
          border: '2px solid rgba(255, 255, 255, 0.85)',
          boxShadow: '0 8px 22px rgba(0,0,0,0.45)',
          opacity: enter,
          transform: `translateY(${(1 - enter) * -14}px) scale(${(0.88 + enter * 0.12) * pulse})`,
        }}
      >
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none">
          <path
            d="M12 3a6 6 0 0 0-6 6v4l-2 2.5V17h16v-1.5L18 13V9a6 6 0 0 0-6-6Z"
            fill="#FFFFFF"
          />
          <path d="M9.8 18a2.4 2.4 0 0 0 4.4 0" fill="#FFFFFF" />
        </svg>
        <span
          style={{
            color: '#FFFFFF',
            fontFamily: '"Noto Sans", system-ui, sans-serif',
            fontSize: 22,
            fontWeight: 900,
            letterSpacing: '0.06em',
            lineHeight: 1,
          }}
        >
          SUBSCRIBE
        </span>
      </div>
    </AbsoluteFill>
  );
};

export const NewsShort: React.FC<ShortProps> = (props) => {
  const { fps } = useVideoConfig();
  const transitionFrames = 6;

  return (
    <AbsoluteFill style={{ backgroundColor: '#0B0F17' }}>
      <Audio src={staticFile(props.audio_rel)} />
      <TransitionSeries>
        {props.scenes.map((scene, idx) => {
          const baseFrames = Math.max(18, Math.round(scene.duration_sec * fps));
          const isLast = idx === props.scenes.length - 1;
          const paddedFrames = isLast ? baseFrames : baseFrames + transitionFrames;
          return (
            <React.Fragment key={scene.scene_index}>
              <TransitionSeries.Sequence durationInFrames={paddedFrames}>
                <SceneVisual
                  scene={scene}
                  accentHex={props.accent_hex}
                  durationInFrames={paddedFrames}
                />
              </TransitionSeries.Sequence>
              {!isLast && (
                <TransitionSeries.Transition
                  presentation={idx % 2 === 0 ? fade() : slide({ direction: 'from-right' })}
                  timing={linearTiming({ durationInFrames: transitionFrames })}
                />
              )}
            </React.Fragment>
          );
        })}
      </TransitionSeries>

      <HookBannerOverlay line1={props.hook_line_1} line2={props.hook_line_2} />
      <SubscribeBadge />
      <CaptionOverlay captions={props.captions} accentHex={props.accent_hex} />
    </AbsoluteFill>
  );
};

export const ShortsThumb: React.FC<ShortProps> = (props) => {
  const hero = props.scenes.find((s) => s.asset_kind === 'image' && s.asset_rel);
  return (
    <AbsoluteFill style={{ backgroundColor: '#0D1117', justifyContent: 'flex-end', padding: '72px 64px 140px 64px' }}>
      {hero && (
        <Img
          src={staticFile(hero.asset_rel)}
          style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', opacity: 1 }}
        />
      )}
      <AbsoluteFill
        style={{ background: 'linear-gradient(180deg, rgba(13,17,23,0) 42%, rgba(13,17,23,0.72) 68%, rgba(13,17,23,0.95) 100%)' }}
      />
      <div style={{ position: 'relative', zIndex: 2, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20 }}>
        {props.hook_kicker && (
          <div
            style={{
              backgroundColor: props.accent_hex || '#12B5CB',
              color: '#0B0F17',
              fontFamily: '"Noto Sans", sans-serif',
              fontSize: 32,
              fontWeight: 900,
              letterSpacing: 2,
              padding: '10px 26px',
              borderRadius: 999,
              textTransform: 'uppercase',
              boxShadow: '0 8px 24px rgba(0,0,0,0.65)',
            }}
          >
            {props.hook_kicker}
          </div>
        )}
        <div
          style={{
            fontFamily: '"Noto Sans", sans-serif',
            fontSize: 82,
            fontWeight: 900,
            color: '#FFFFFF',
            lineHeight: 1.08,
            textAlign: 'center',
            textTransform: 'uppercase',
            WebkitTextStroke: '3px #0B0F17',
            textShadow: '0 8px 26px rgba(0,0,0,0.95)',
          }}
        >
          {props.thumbnail_headline}
        </div>
      </div>
    </AbsoluteFill>
  );
};
