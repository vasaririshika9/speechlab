import { useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Clock3,
  Copy,
  Download,
  FolderOutput,
  Headphones,
  Pause,
  Play,
  Search,
  Target,
  Volume2,
  VolumeX,
  Zap,
} from 'lucide-react';
import {
  getAnalysis,
  getTranscription,
  searchTranscription,
  startTranscription,
} from '@/lib/api';
import type {
  AnalysisResponse,
  FeaturePoint,
  GroundedFinding,
  TranscriptionResponse,
  TranscriptSearchMatch,
} from '@/types/api';

function formatTime(seconds: number): string {
  if (isNaN(seconds) || !isFinite(seconds) || seconds < 0) return '0:00';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s < 10 ? '0' : ''}${s}`;
}

function buildSvgPath(points: FeaturePoint[], width = 600, height = 70): string {
  if (points.length === 0) return '';
  if (points.length === 1) return `M0 ${height / 2} L${width} ${height / 2}`;
  const minT = points[0].time;
  const maxT = Math.max(minT + 0.01, points[points.length - 1].time);
  const values = points.map((p) => p.value);
  const minV = Math.min(...values);
  const maxV = Math.max(minV + 0.0001, ...values);
  return points
    .map((p, idx) => {
      const x = ((p.time - minT) / (maxT - minT)) * width;
      const y = height - 8 - ((p.value - minV) / (maxV - minV)) * (height - 16);
      return `${idx === 0 ? 'M' : 'L'}${x.toFixed(1)} ${y.toFixed(1)}`;
    })
    .join(' ');
}

export interface ResultsPanelProps {
  recording: {
    id?: string;
    title: string;
    audioUrl: string;
    duration: number;
    fileSize?: string;
    transcript: string;
    isSample: boolean;
    savedDate?: string;
    speakerName?: string;
  };
  profileDisplayName: string;
  onBack: () => void;
  onPractice: () => void;
}

export function ResultsPanel({
  recording,
  profileDisplayName,
  onBack,
  onPractice,
}: ResultsPanelProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(recording.duration || 0);
  const [activeTab, setActiveTab] = useState<'rate' | 'pitch' | 'energy'>('energy');
  const [selectedFinding, setSelectedFinding] = useState(0);
  const [copied, setCopied] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [audioError, setAudioError] = useState<string | null>(null);

  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [transcription, setTranscription] = useState<TranscriptionResponse | null>(null);
  const [loadingData, setLoadingData] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [transcribing, setTranscribing] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [searchMatches, setSearchMatches] = useState<TranscriptSearchMatch[] | null>(null);
  const [exportFormat, setExportFormat] = useState<'json' | 'csv' | 'txt'>('json');

  useEffect(() => {
    setCurrentTime(0);
    setPlaying(false);
    setDuration(recording.duration || 0);
    setAudioError(null);
    setSearchMatches(null);
    setSearchQuery('');
  }, [recording.audioUrl, recording.duration]);

  // Fetch real analysis & transcription when viewing a backend-persisted recording
  useEffect(() => {
    if (!recording.id) {
      setAnalysis(null);
      setTranscription(null);
      return;
    }
    let cancelled = false;
    setLoadingData(true);
    setApiError(null);

    Promise.all([getAnalysis(recording.id), getTranscription(recording.id)])
      .then(([an, tr]) => {
        if (cancelled) return;
        setAnalysis(an);
        setTranscription(tr);
        if (an.metadata.duration_seconds > 0) {
          setDuration(an.metadata.duration_seconds);
        }
        if (tr.status === 'processing') {
          setTranscribing(true);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setApiError(err instanceof Error ? err.message : 'Failed to load analysis data.');
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingData(false);
      });

    return () => {
      cancelled = true;
    };
  }, [recording.id]);

  // Poll transcription status while background job is running
  useEffect(() => {
    if (!recording.id || !transcribing) return;
    const timer = window.setInterval(async () => {
      try {
        const tr = await getTranscription(recording.id!);
        setTranscription(tr);
        if (tr.status === 'completed' || tr.status === 'failed') {
          setTranscribing(false);
          if (tr.status === 'completed') {
            const an = await getAnalysis(recording.id!);
            setAnalysis(an);
          }
        }
      } catch {
        // Keep polling transiently
      }
    }, 2500);
    return () => clearInterval(timer);
  }, [recording.id, transcribing]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;

    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onTimeUpdate = () => setCurrentTime(audio.currentTime);
    const onLoadedMetadata = () => {
      if (audio.duration && Number.isFinite(audio.duration) && audio.duration > 0) {
        setDuration(audio.duration);
      }
      setAudioError(null);
    };
    const onEnded = () => {
      setPlaying(false);
      setCurrentTime(audio.duration || 0);
    };
    const onError = () => {
      setAudioError('Audio file could not be loaded or played. Check backend connectivity.');
      setPlaying(false);
    };

    audio.addEventListener('play', onPlay);
    audio.addEventListener('pause', onPause);
    audio.addEventListener('timeupdate', onTimeUpdate);
    audio.addEventListener('loadedmetadata', onLoadedMetadata);
    audio.addEventListener('ended', onEnded);
    audio.addEventListener('error', onError);
    return () => {
      audio.removeEventListener('play', onPlay);
      audio.removeEventListener('pause', onPause);
      audio.removeEventListener('timeupdate', onTimeUpdate);
      audio.removeEventListener('loadedmetadata', onLoadedMetadata);
      audio.removeEventListener('ended', onEnded);
      audio.removeEventListener('error', onError);
    };
  }, [recording.audioUrl]);

  const togglePlay = async () => {
    const audio = audioRef.current;
    if (!audio) return;
    try {
      if (audio.paused) {
        setAudioError(null);
        await audio.play();
      } else {
        audio.pause();
      }
    } catch (err) {
      setAudioError(err instanceof Error ? err.message : 'Playback could not start.');
      setPlaying(false);
    }
  };

  const scrubTo = (sec: number) => {
    const target = Math.max(0, Math.min(duration || 1, sec));
    setCurrentTime(target);
    if (audioRef.current) {
      audioRef.current.currentTime = target;
    }
  };

  const replaySegment = async (start: number) => {
    scrubTo(start);
    if (audioRef.current) {
      try {
        await audioRef.current.play();
      } catch (err) {
        setAudioError(err instanceof Error ? err.message : 'Playback could not start.');
      }
    }
  };

  const handleTranscribe = async () => {
    if (!recording.id) return;
    setApiError(null);
    setTranscribing(true);
    try {
      const started = await startTranscription(recording.id, {
        wordTimestamps: true,
        runAnalysis: true,
      });
      setTranscription(started);
      if (started.status === 'completed' || started.status === 'failed') {
        setTranscribing(false);
      }
    } catch (err) {
      setTranscribing(false);
      setApiError(err instanceof Error ? err.message : 'Failed to start transcription.');
    }
  };

  const handleSearch = async () => {
    if (!recording.id || !searchQuery.trim()) return;
    try {
      const res = await searchTranscription(recording.id, searchQuery.trim());
      setSearchMatches(res.matches);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Transcript search failed.');
    }
  };

  const transcriptText =
    (transcription?.text && transcription.text.trim()) || recording.transcript || '';
  const segments = transcription?.segments ?? [];
  const findings: GroundedFinding[] = analysis?.findings ?? [];
  const waveformPeaks = analysis?.waveform_peaks ?? [];
  const contourPoints =
    activeTab === 'rate'
      ? analysis?.rate_contour ?? []
      : activeTab === 'pitch'
      ? analysis?.pitch_contour ?? []
      : analysis?.energy_contour ?? [];
  const contourPath = buildSvgPath(contourPoints);

  const handleCopy = () => {
    if (!transcriptText) return;
    navigator.clipboard.writeText(transcriptText);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleExport = () => {
    const payload =
      exportFormat === 'json'
        ? JSON.stringify({ recording, transcription, analysis }, null, 2)
        : exportFormat === 'csv'
        ? [
            'category,title,time_range,observed_value,severity',
            ...findings.map(
              (f) =>
                `"${f.category}","${f.title}","${f.time_range}","${f.observed_value}","${f.severity}"`
            ),
          ].join('\n')
        : transcriptText || 'No transcript available.';
    const blob = new Blob([payload], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `speechlab-${recording.id || 'sample'}.${exportFormat}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const progressPct = duration > 0 ? (currentTime / duration) * 100 : 0;

  return (
    <div className="results-demo">
      <audio ref={audioRef} src={recording.audioUrl} preload="metadata" style={{ display: 'none' }} />

      <button className="results-back-link" onClick={onBack}>
        <ArrowLeft size={16} /> Back to recordings
      </button>

      <div className="results-main-header">
        <div className="section-kicker">
          {recording.isSample ? 'SAMPLE RECORDING' : 'SAVED RECORDING'}
        </div>
        <h2>{recording.title}</h2>
        <p>
          Saved {recording.savedDate || 'Recent take'} ·{' '}
          {recording.speakerName || profileDisplayName || 'SpeechLab speaker'}
          {analysis?.metadata.sample_rate ? ` · ${analysis.metadata.sample_rate} Hz` : ''}
          {analysis?.metadata.channels ? ` · ${analysis.metadata.channels} ch` : ''}
        </p>
      </div>

      {(audioError || apiError) && (
        <div className="auth-backend-alert" role="alert" style={{ marginBottom: '16px' }}>
          <AlertCircle size={16} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>{audioError || apiError}</div>
        </div>
      )}

      {/* Playback Card */}
      <div className="playback-card">
        <div className="playback-card-head">
          <div className="audio-icon-holder">
            <Headphones size={22} />
          </div>
          <div>
            <div className="section-kicker">PRIVATE PLAYBACK</div>
            <h3>Listen back to your take.</h3>
          </div>
        </div>

        <div className="playback-controls-row">
          <button
            className="play-toggle-btn"
            onClick={() => void togglePlay()}
            aria-label={playing ? 'Pause' : 'Play'}
          >
            {playing ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: '2px' }} />}
          </button>
          <div
            style={{
              flex: 1,
              position: 'relative',
              height: '6px',
              background: 'var(--color-border)',
              borderRadius: '3px',
              cursor: 'pointer',
            }}
            onClick={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              scrubTo(((e.clientX - rect.left) / rect.width) * duration);
            }}
          >
            <div
              style={{
                width: `${Math.min(100, Math.max(0, progressPct))}%`,
                height: '100%',
                background: 'var(--color-primary)',
                borderRadius: '3px',
              }}
            />
          </div>
          <span className="audio-meta-text">
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
          <button
            onClick={() => {
              if (!audioRef.current) return;
              audioRef.current.muted = !isMuted;
              setIsMuted(!isMuted);
            }}
            style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--color-text-secondary)' }}
            title={isMuted ? 'Unmute' : 'Mute'}
          >
            {isMuted ? <VolumeX size={16} /> : <Volume2 size={16} />}
          </button>
        </div>

        <div className="audio-meta-text">
          {recording.title} · {recording.fileSize || '—'} · {formatTime(duration)}
          {analysis?.metrics.speaking_rate_wpm != null
            ? ` · ${analysis.metrics.speaking_rate_wpm.toFixed(0)} WPM`
            : ''}
          {analysis?.metrics.long_pause_count != null && recording.id
            ? ` · ${analysis.metrics.long_pause_count} long pause(s)`
            : ''}
        </div>
      </div>

      {/* Acoustic Feature Curves & Waveform */}
      <div className="waveform-section-card">
        <div className="feature-tabs">
          <button className={activeTab === 'energy' ? 'active' : ''} onClick={() => setActiveTab('energy')}>
            Energy
          </button>
          <button className={activeTab === 'pitch' ? 'active' : ''} onClick={() => setActiveTab('pitch')}>
            Pitch contour
          </button>
          <button className={activeTab === 'rate' ? 'active' : ''} onClick={() => setActiveTab('rate')}>
            Speech rate
          </button>
        </div>

        <div style={{ height: '70px', position: 'relative', margin: '10px 0' }}>
          {contourPath ? (
            <svg viewBox="0 0 600 70" preserveAspectRatio="none" style={{ width: '100%', height: '100%' }}>
              <path d={contourPath} fill="none" stroke="#C83218" strokeWidth="2" />
            </svg>
          ) : (
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)', paddingTop: '22px' }}>
              {loadingData
                ? 'Extracting acoustic contour…'
                : activeTab === 'rate'
                ? 'Run transcription to compute segment-by-segment speech rate.'
                : 'No acoustic contour available for this recording.'}
            </div>
          )}
        </div>

        <div
          className="waveform-track"
          onClick={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            scrubTo(((e.clientX - rect.left) / rect.width) * duration);
          }}
        >
          <div className="waveform-bars">
            {(waveformPeaks.length > 0 ? waveformPeaks : Array.from({ length: 80 }, () => 0.15)).map(
              (peak, i, arr) => {
                const isPast = (i / arr.length) * 100 <= progressPct;
                const heightPct = Math.max(8, Math.min(100, peak * 100));
                return <i key={i} className={isPast ? 'past' : ''} style={{ height: `${heightPct}%` }} />;
              }
            )}
          </div>

          <div className="waveform-playhead" style={{ left: `${Math.min(100, Math.max(0, progressPct))}%` }}>
            <span className="playhead-time">{formatTime(currentTime)}</span>
          </div>

          {findings.map((f, index) => {
            const leftPct = duration > 0 ? (f.start / duration) * 100 : 0;
            const widthPct = duration > 0 ? ((f.end - f.start) / duration) * 100 : 2.5;
            return (
              <div
                key={f.id}
                className={`waveform-finding ${index === selectedFinding ? 'selected' : ''}`}
                style={{ left: `${leftPct}%`, width: `${Math.max(widthPct, 2.5)}%` }}
                onClick={(e) => {
                  e.stopPropagation();
                  setSelectedFinding(index);
                  void replaySegment(f.start);
                }}
              >
                <span className="finding-num">{index + 1}</span>
              </div>
            );
          })}
        </div>

        <div className="waveform-controls">
          <button onClick={() => scrubTo(currentTime - 5)} disabled={currentTime <= 0}>
            <ArrowLeft size={14} /> −5s
          </button>
          <button onClick={() => void togglePlay()}>
            {playing ? <Pause size={14} /> : <Play size={14} />} {playing ? 'Pause' : 'Play'}
          </button>
          <button onClick={() => scrubTo(currentTime + 5)} disabled={currentTime >= duration}>
            +5s <ArrowRight size={14} />
          </button>
          <span className="waveform-time-display">
            {Math.floor(currentTime)}s / {Math.floor(duration)}s
          </span>
        </div>
      </div>

      {/* Speech Transcription Card */}
      <div className="transcription-card">
        <div className="transcription-head">
          <div className="section-kicker">SPEECH TRANSCRIPTION</div>
          <span className="completed-badge">
            <CheckCircle2 size={12} />{' '}
            {transcription ? transcription.status.toUpperCase() : recording.isSample ? 'SAMPLE' : 'READY'}
          </span>
        </div>

        <h3>A written version of your take.</h3>
        <p>
          Powered by <strong>faster-whisper</strong> on the FastAPI backend with language detection
          and timestamped segments.
        </p>

        <div className="transcript-actions-bar">
          <div>
            <strong>
              {transcription?.language
                ? `Detected language: ${transcription.language.toUpperCase()}`
                : 'Transcript controls'}
            </strong>
            <small>
              {transcription?.error_message
                ? transcription.error_message
                : transcribing
                ? 'Transcription is running in the background…'
                : transcription?.word_count
                ? `${transcription.word_count} words · ${segments.length} timestamped segments`
                : 'Click Transcribe recording to generate real speech-to-text output.'}
            </small>
          </div>
          {recording.id && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={transcribing}
              onClick={() => void handleTranscribe()}
            >
              {transcribing
                ? 'Transcribing…'
                : transcription?.status === 'completed'
                ? 'Re-transcribe'
                : 'Transcribe recording'}
            </button>
          )}
        </div>

        {recording.id && segments.length > 0 && (
          <div style={{ display: 'flex', gap: '8px', marginBottom: '14px' }}>
            <input
              type="text"
              className="form-input"
              placeholder="Search word or phrase to jump to timestamp…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void handleSearch();
              }}
            />
            <button type="button" className="btn btn-outline" onClick={() => void handleSearch()}>
              <Search size={14} /> Find
            </button>
          </div>
        )}

        {searchMatches && (
          <div style={{ marginBottom: '14px', fontSize: '12px', display: 'grid', gap: '6px' }}>
            {searchMatches.length === 0 ? (
              <span style={{ color: 'var(--color-text-secondary)' }}>
                No matching segments found for “{searchQuery}”.
              </span>
            ) : (
              searchMatches.map((m) => (
                <button
                  key={`${m.segment_id}-${m.start}`}
                  type="button"
                  onClick={() => void replaySegment(m.start)}
                  style={{
                    textAlign: 'left',
                    padding: '8px 12px',
                    borderRadius: '8px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-bg)',
                  }}
                >
                  <strong style={{ color: 'var(--color-primary)' }}>{m.time_range}</strong> — {m.text}
                </button>
              ))
            )}
          </div>
        )}

        <div className="transcript-body-box">
          <div className="transcript-body-header">
            <h4>What was said.</h4>
            <button
              type="button"
              className="btn btn-outline btn-pill"
              onClick={handleCopy}
              disabled={!transcriptText}
            >
              {copied ? <Check size={14} /> : <Copy size={14} />}{' '}
              {copied ? 'Copied' : 'Copy transcript'}
            </button>
          </div>
          <p className="transcript-text-content">
            {transcriptText || 'No transcript yet. Run transcription to generate text and word timestamps.'}
          </p>

          {segments.length > 0 && (
            <div style={{ display: 'grid', gap: '8px', marginTop: '16px', borderTop: '1px solid var(--color-border)', paddingTop: '14px' }}>
              {segments.map((seg) => (
                <button
                  key={seg.id}
                  type="button"
                  onClick={() => void replaySegment(seg.start)}
                  style={{
                    textAlign: 'left',
                    padding: '8px 10px',
                    borderRadius: '8px',
                    border: '1px solid var(--color-border)',
                    background: 'var(--color-surface)',
                    fontSize: '13px',
                  }}
                >
                  <span style={{ fontFamily: 'var(--font-mono)', fontSize: '11px', color: 'var(--color-primary)', marginRight: '10px' }}>
                    {formatTime(seg.start)}–{formatTime(seg.end)}
                  </span>
                  {seg.text}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Findings & Coaching Card */}
      <div className="coach-section-card">
        <div className="coach-header-row">
          <div>
            <div className="section-kicker">EVIDENCE-BACKED GUIDANCE</div>
            <h3>Speech Improvement Coach.</h3>
          </div>
          <Target size={24} />
        </div>

        <div className="focus-areas-strip">
          <div className="focus-star-badge">
            <Zap size={18} />
          </div>
          <div className="focus-strip-info">
            <strong>
              {findings.length} grounded finding(s) for this take.
            </strong>
            <small>
              {analysis
                ? `${analysis.metrics.word_count} words · ${formatTime(duration)} audio · ${analysis.pipeline_version}`
                : 'Upload or select a saved recording to compute real findings.'}
            </small>
          </div>
        </div>

        {findings.length === 0 ? (
          <div style={{ padding: '16px 0', color: 'var(--color-text-secondary)', fontSize: '13px' }}>
            {loadingData
              ? 'Analyzing recording…'
              : 'No delivery issues crossed the configured thresholds for this take.'}
          </div>
        ) : (
          findings.map((f, i) => (
            <div key={f.id} className="coach-finding-box">
              <div className="finding-item-top">
                <span className="priority-badge">
                  {f.severity === 'priority' ? 'Priority focus' : 'Worth practising'}
                </span>
                <button
                  className="replay-time-link"
                  onClick={() => {
                    setSelectedFinding(i);
                    void replaySegment(f.start);
                  }}
                >
                  <Clock3 size={13} /> {f.time_range} Replay segment
                </button>
              </div>
              <h4>{f.title}</h4>
              <p>{f.detail}</p>
              <div className="measured-evidence-bar">
                <span>MEASURED EVIDENCE</span>
                <strong>{f.observed_value}</strong>
              </div>
              <div className="suggestion-section">
                <div>
                  <span className="section-kicker" style={{ display: 'block', marginBottom: '4px' }}>
                    SUGGESTION
                  </span>
                  <p>{f.exercise}</p>
                </div>
                <button className="practice-this-btn" onClick={onPractice}>
                  <Play size={13} /> Practice this
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Export Panel */}
      <div className="export-panel">
        <div className="export-header">
          <div>
            <div className="section-kicker">/ EXPORT ANALYSIS</div>
            <h3>Save your evidence</h3>
          </div>
          <FolderOutput size={22} />
        </div>
        <p>Export findings, transcript, and acoustic metrics from this recording.</p>
        <div className="export-formats">
          {(['json', 'csv', 'txt'] as const).map((fmt) => (
            <button
              key={fmt}
              className={exportFormat === fmt ? 'active' : ''}
              onClick={() => setExportFormat(fmt)}
            >
              {fmt.toUpperCase()}
            </button>
          ))}
        </div>
        <div className="export-actions">
          <button type="button" className="btn btn-primary" onClick={handleExport}>
            <Download size={15} /> Download {exportFormat.toUpperCase()}
          </button>
        </div>
      </div>
    </div>
  );
}
