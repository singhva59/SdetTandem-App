import React from 'react';
import { useCurrentFrame, useVideoConfig } from 'remotion';
import { Caption } from '@remotion/captions';

interface CartoonAnchorProps {
  captions: Caption[];
  accentHex: string;
}

export const CartoonAnchor: React.FC<CartoonAnchorProps> = ({ captions, accentHex }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentMs = (frame / fps) * 1000;

  const isSpeaking = captions.some(
    (c) => currentMs >= c.startMs && currentMs <= c.endMs + 30
  );

  // Subtle idle nod & syllable mouth movement
  const bobY = Math.sin(frame / 7) * 2.5;
  const mouthOpen = isSpeaking ? 4 + Math.abs(Math.sin(frame * 0.9)) * 10 : 1.5;
  const blink = frame % 95 >= 91;

  return (
    <div
      style={{
        position: 'absolute',
        top: 292,
        right: 60,
        width: 170,
        height: 170,
        borderRadius: 28,
        backgroundColor: 'rgba(15, 23, 42, 0.92)',
        border: `3px solid ${accentHex}`,
        boxShadow: '0 12px 30px rgba(0,0,0,0.55)',
        overflow: 'hidden',
        display: 'flex',
        alignItems: 'flex-end',
        justifyContent: 'center',
      }}
    >
      <svg
        width="160"
        height="160"
        viewBox="0 0 160 160"
        style={{ transform: `translateY(${bobY}px)` }}
      >
        {/* Suit & Tie */}
        <path d="M25 160 C28 122 50 112 80 112 C110 112 132 122 135 160 Z" fill="#1E293B" />
        <polygon points="72,114 88,114 84,155 76,155" fill={accentHex} />
        <polygon points="64,112 80,124 96,112 80,108" fill="#F8FAFC" />

        {/* Neck & Head */}
        <rect x="68" y="96" width="24" height="20" rx="8" fill="#E0A97B" />
        <circle cx="80" cy="68" r="34" fill="#F1C29B" />

        {/* Hair */}
        <path
          d="M46 66 C45 36 64 26 84 28 C104 30 116 44 114 66 C110 48 96 42 80 42 C64 42 50 48 46 66 Z"
          fill="#1E1B18"
        />

        {/* Glasses */}
        <rect x="55" y="57" width="20" height="14" rx="4" fill="none" stroke="#0F172A" strokeWidth="2.5" />
        <rect x="85" y="57" width="20" height="14" rx="4" fill="none" stroke="#0F172A" strokeWidth="2.5" />
        <line x1="75" y1="63" x2="85" y2="63" stroke="#0F172A" strokeWidth="2.5" />

        {/* Eyes */}
        {blink ? (
          <>
            <line x1="60" y1="64" x2="70" y2="64" stroke="#0F172A" strokeWidth="2.5" strokeLinecap="round" />
            <line x1="90" y1="64" x2="100" y2="64" stroke="#0F172A" strokeWidth="2.5" strokeLinecap="round" />
          </>
        ) : (
          <>
            <circle cx="65" cy="64" r="3.2" fill="#0F172A" />
            <circle cx="95" cy="64" r="3.2" fill="#0F172A" />
          </>
        )}

        {/* Animated Lip-Sync Mouth */}
        <ellipse cx="80" cy="84" rx="9" ry={mouthOpen} fill="#7F1D1D" />
        {mouthOpen > 5 && <rect x="74" y="79" width="12" height="3" rx="1" fill="#FFFFFF" />}
      </svg>
    </div>
  );
};
