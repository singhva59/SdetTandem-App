import React, { useMemo } from 'react';
import { spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { Caption } from '@remotion/captions';

interface SpeakerCaption extends Caption {
  speaker?: string;
  speakerColor?: string;
}

interface CaptionPage {
  startMs: number;
  durationMs: number;
  speakerColor?: string;
  tokens: {
    text: string;
    fromMs: number;
    toMs: number;
    speakerColor?: string;
  }[];
}

function buildCaptionPages(captions: SpeakerCaption[]): CaptionPage[] {
  if (!captions.length) return [];

  // Split first into speaker + sentence clauses so unrelated sentences never bleed together
  const clauses: SpeakerCaption[][] = [];
  let cur: SpeakerCaption[] = [];
  for (const cap of captions) {
    const word = cap.text.trim();
    if (!word) continue;
    const prev = cur[cur.length - 1];
    const speakerChanged = prev && cap.speaker && prev.speaker && cap.speaker !== prev.speaker;
    if (speakerChanged && cur.length) {
      clauses.push(cur);
      cur = [];
    }
    cur.push(cap);
    if (/[.?!]$/.test(word)) {
      clauses.push(cur);
      cur = [];
    }
  }
  if (cur.length) clauses.push(cur);

  // Break each clause into balanced 2-4 word mobile-legible cards (avoid 1-word orphans)
  const pages: CaptionPage[] = [];
  for (const clause of clauses) {
    let i = 0;
    while (i < clause.length) {
      let take = 0;
      let chars = 0;
      while (i + take < clause.length && take < 4) {
        const wLen = clause[i + take].text.trim().length;
        if (take >= 2 && chars + wLen > 24) break;
        chars += wLen + 1;
        take += 1;
      }
      // Avoid leaving a trailing 1-word orphan at end of clause
      if (clause.length - (i + take) === 1 && take >= 3) {
        take -= 1;
      }
      take = Math.max(1, take);
      const chunk = clause.slice(i, i + take);
      const startMs = chunk[0].startMs;
      const endMs = chunk[chunk.length - 1].endMs;
      pages.push({
        startMs,
        durationMs: Math.max(200, endMs - startMs),
        speakerColor: chunk[0].speakerColor,
        tokens: chunk.map((c) => ({
          text: c.text.trim(),
          fromMs: c.startMs,
          toMs: c.endMs,
          speakerColor: c.speakerColor,
        })),
      });
      i += take;
    }
  }
  return pages;
}

interface CaptionOverlayProps {
  captions: SpeakerCaption[];
  accentHex: string;
}

export const CaptionOverlay: React.FC<CaptionOverlayProps> = ({ captions, accentHex }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentMs = (frame / fps) * 1000;

  const pages = useMemo(() => buildCaptionPages(captions), [captions]);

  const activePage = pages.find(
    (p, idx) => {
      const next = pages[idx + 1];
      const upper = next ? Math.min(next.startMs, p.startMs + p.durationMs + 60) : p.startMs + p.durationMs + 80;
      return currentMs >= p.startMs && currentMs < upper;
    }
  );

  if (!activePage) {
    return null;
  }

  const activeToken =
    activePage.tokens.find((t) => currentMs >= t.fromMs && currentMs < t.toMs) ||
    activePage.tokens[0];
  const activeColor = activeToken?.speakerColor || activePage.speakerColor || accentHex;

  const pageStartFrame = Math.floor((activePage.startMs / 1000) * fps);
  const pagePop = spring({
    frame: Math.max(0, frame - pageStartFrame),
    fps,
    config: { damping: 14, stiffness: 180 },
  });

  return (
    <div
      style={{
        position: 'absolute',
        left: 60,
        right: 150,
        top: 1235,
        height: 200,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        pointerEvents: 'none',
        transform: `scale(${0.92 + pagePop * 0.08})`,
      }}
    >
      <div
        style={{
          backgroundColor: 'rgba(12, 16, 24, 0.84)',
          borderRadius: 18,
          padding: '16px 26px',
          borderLeft: `6px solid ${activeColor}`,
          maxWidth: '100%',
          boxShadow: '0 10px 28px rgba(0,0,0,0.45)',
        }}
      >
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            justifyContent: 'center',
            alignItems: 'baseline',
            columnGap: 16,
            rowGap: 6,
            fontFamily: '"Noto Sans", "DejaVu Sans", system-ui, sans-serif',
            fontSize: 50,
            fontWeight: 800,
            lineHeight: 1.24,
            letterSpacing: '0.01em',
          }}
        >
          {activePage.tokens.map((tok, i) => {
            const isActive = currentMs >= tok.fromMs && currentMs < tok.toMs;
            return (
              <span
                key={`${tok.fromMs}-${i}`}
                style={{
                  display: 'inline-block',
                  padding: '0 2px',
                  transform: isActive ? 'scale(1.04)' : 'scale(1)',
                  transformOrigin: 'center bottom',
                  color: isActive ? activeColor : '#FFFFFF',
                  textShadow: '0 2px 6px rgba(0,0,0,0.65)',
                }}
              >
                {tok.text}
              </span>
            );
          })}
        </div>
      </div>
    </div>
  );
};
