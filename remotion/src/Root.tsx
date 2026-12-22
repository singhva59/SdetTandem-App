import React from 'react';
import { Composition, Still } from 'remotion';
import { NewsShort, ShortsThumb, ShortProps } from './NewsShort';

const defaultProps: ShortProps = {
  total_duration_sec: 30,
  audio_rel: 'run/master_audio.m4a',
  captions: [],
  hook_kicker: 'INDIA BRIEF',
  headline: 'Daily News Brief',
  source_label: 'The Hindu / PIB',
  accent_hex: '#1A73E8',
  thumbnail_headline: 'TODAY IN 30 SECONDS',
  channel_handle: '@trendinshortsdaily',
  scenes: [],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="NewsShort"
        component={NewsShort}
        fps={30}
        width={1080}
        height={1920}
        durationInFrames={900}
        defaultProps={defaultProps}
        calculateMetadata={({ props }) => ({
          durationInFrames: Math.max(90, Math.ceil(props.total_duration_sec * 30)),
        })}
      />
      <Still
        id="ShortsThumb"
        component={ShortsThumb}
        width={1080}
        height={1920}
        defaultProps={defaultProps}
      />
    </>
  );
};
