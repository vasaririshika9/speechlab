import { useEffect, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  AudioLines,
  BarChart3,
  FileAudio,
  Plus,
  RefreshCw,
  Target,
  Trash2,
  TrendingUp,
} from 'lucide-react';
import {
  deleteRecording,
  getDashboardMetrics,
  listRecordings,
  resolveAudioUrl,
} from '@/lib/api';
import type { DashboardMetricsResponse, RecordingSummary } from '@/types/api';

function formatDuration(seconds: number | null | undefined): string {
  if (!seconds || !Number.isFinite(seconds) || seconds <= 0) return '—';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s < 10 ? '0' : ''}${s}`;
}

export interface OverviewPanelProps {
  profileDisplayName: string;
  profileEmail: string;
  onNavigateLanding: () => void;
  onNewAnalysis: () => void;
  onOpenRecording: (rec: {
    id: string;
    title: string;
    audioUrl: string;
    duration: number;
    fileSize: string;
    transcript: string;
    isSample: false;
    savedDate: string;
    speakerName: string;
  }) => void;
}

export function OverviewPanel({
  profileDisplayName,
  profileEmail,
  onNavigateLanding,
  onNewAnalysis,
  onOpenRecording,
}: OverviewPanelProps) {
  const [metrics, setMetrics] = useState<DashboardMetricsResponse | null>(null);
  const [recordings, setRecordings] = useState<RecordingSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [metricsData, listData] = await Promise.all([
        getDashboardMetrics(),
        listRecordings(),
      ]);
      setMetrics(metricsData);
      setRecordings(listData.items);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Could not reach SpeechLab backend API. Verify the FastAPI server is running.'
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    try {
      await deleteRecording(id);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete recording.');
    } finally {
      setDeletingId(null);
    }
  };

  const pacePoints = metrics?.pace_history ?? [];
  const maxWpm = Math.max(180, ...pacePoints.map((p) => p.value));
  const minWpm = Math.min(80, ...pacePoints.map((p) => p.value));
  const wpmSpan = Math.max(1, maxWpm - minWpm);

  return (
    <div className="overview-content">
      <div className="dashboard-hero">
        <div>
          <button className="results-back-link" onClick={onNavigateLanding}>
            <ArrowLeft size={15} /> Back to home
          </button>
          <div className="section-kicker">PERSONAL PROGRESS DASHBOARD</div>
          <h2>
            {profileDisplayName
              ? `${profileDisplayName}’s Speaking Progress`
              : 'Your Speaking Progress'}
          </h2>
          <p>
            {profileEmail ? `Signed in as ${profileEmail}. ` : ''}
            Live measurements loaded directly from your SpeechLab backend API and saved recordings.
          </p>
        </div>

        <div className="dashboard-range-pill">
          <span>Backend data</span>
          <strong>{loading ? 'Loading…' : `${metrics?.total_recordings ?? 0} takes`}</strong>
          <small>
            {metrics?.completed_transcriptions ?? 0} transcribed ·{' '}
            {metrics?.completed_analyses ?? 0} analysed
          </small>
        </div>
      </div>

      {error && (
        <div
          className="auth-backend-alert"
          role="alert"
          style={{ marginBottom: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '12px' }}
        >
          <div style={{ display: 'flex', gap: '10px', alignItems: 'flex-start' }}>
            <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
            <div>
              <strong>Unable to load backend data</strong>
              <p style={{ margin: '4px 0 0', fontSize: '12px' }}>{error}</p>
            </div>
          </div>
          <button type="button" className="btn btn-outline" onClick={() => void loadData()}>
            <RefreshCw size={14} /> Retry
          </button>
        </div>
      )}

      <div className="metrics-grid-four">
        <div className="metric-stat-card">
          <div className="metric-icon-badge">
            <BarChart3 size={18} />
          </div>
          <div className="metric-label">SAVED RECORDINGS</div>
          <div className="metric-value">{loading ? '…' : (metrics?.total_recordings ?? 0)}</div>
          <div className="metric-sub">Uploaded or recorded in your workspace</div>
        </div>

        <div className="metric-stat-card">
          <div className="metric-icon-badge">
            <TrendingUp size={18} />
          </div>
          <div className="metric-label">LATEST SPEAKING PACE</div>
          <div className="metric-value">
            {loading
              ? '…'
              : metrics?.latest_wpm != null
              ? `${metrics.latest_wpm.toFixed(0)} WPM`
              : '—'}
          </div>
          <div className="metric-sub">
            {metrics?.latest_recording_title || 'Transcribe a recording to measure pace'}
          </div>
        </div>

        <div className="metric-stat-card">
          <div className="metric-icon-badge">
            <AudioLines size={18} />
          </div>
          <div className="metric-label">LATEST FILLER RATE</div>
          <div className="metric-value">
            {loading
              ? '…'
              : metrics?.latest_filler_rate != null
              ? `${metrics.latest_filler_rate.toFixed(1)}/min`
              : '—'}
          </div>
          <div className="metric-sub">Detected from completed transcripts</div>
        </div>

        <div className="metric-stat-card">
          <div className="metric-icon-badge">
            <Target size={18} />
          </div>
          <div className="metric-label">COMPLETED ANALYSES</div>
          <div className="metric-value">{loading ? '…' : (metrics?.completed_analyses ?? 0)}</div>
          <div className="metric-sub">Acoustic & temporal grounding ready</div>
        </div>
      </div>

      {/* Pace Over Time Chart */}
      <div className="chart-card-full">
        <div className="chart-card-header">
          <div>
            <div className="section-kicker">SPEAKING PACE</div>
            <h3>Pace over time.</h3>
            <p style={{ color: 'var(--color-text-secondary)', fontSize: '13px', margin: '4px 0 0' }}>
              Individual words-per-minute measurements from recordings with completed transcripts.
            </p>
          </div>
          <TrendingUp size={20} />
        </div>

        {pacePoints.length === 0 ? (
          <div style={{ padding: '32px 0', color: 'var(--color-text-secondary)', fontSize: '13px' }}>
            No completed speaking-rate measurements yet. Upload or record a speech and run transcription to populate this chart.
          </div>
        ) : (
          <div className="interactive-chart-wrap">
            <svg className="chart-svg-main" viewBox="0 0 800 140" preserveAspectRatio="none">
              <defs>
                <linearGradient id="terracotta-fade-live" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#C83218" stopOpacity="0.18" />
                  <stop offset="100%" stopColor="#C83218" stopOpacity="0.0" />
                </linearGradient>
              </defs>
              {(() => {
                const coords = pacePoints.map((pt, i) => {
                  const x =
                    pacePoints.length === 1
                      ? 400
                      : 50 + (i / (pacePoints.length - 1)) * 700;
                  const y = 120 - ((pt.value - minWpm) / wpmSpan) * 95;
                  return { x, y, pt };
                });
                const lineD = coords
                  .map((c, i) => `${i === 0 ? 'M' : 'L'} ${c.x} ${c.y}`)
                  .join(' ');
                const areaD =
                  coords.length > 1
                    ? `${lineD} L ${coords[coords.length - 1].x} 140 L ${coords[0].x} 140 Z`
                    : '';
                return (
                  <>
                    {areaD && <path d={areaD} fill="url(#terracotta-fade-live)" />}
                    {coords.length > 1 && (
                      <path d={lineD} fill="none" stroke="#C83218" strokeWidth="2.5" />
                    )}
                    {coords.map((c) => (
                      <circle key={c.pt.recording_id} cx={c.x} cy={c.y} r="5" fill="#C83218" />
                    ))}
                  </>
                );
              })()}
            </svg>
            <div className="chart-axis-labels">
              {pacePoints.map((pt) => (
                <span key={pt.recording_id}>
                  {pt.date} ({pt.value.toFixed(0)} WPM)
                </span>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Saved Recordings History */}
      <div className="chart-card-full" style={{ marginTop: '20px' }}>
        <div className="chart-card-header">
          <div>
            <div className="section-kicker">RECORDING HISTORY</div>
            <h3>Your saved recordings.</h3>
          </div>
          <button type="button" className="btn btn-primary" onClick={onNewAnalysis}>
            <Plus size={15} /> New recording
          </button>
        </div>

        {loading ? (
          <div style={{ padding: '24px 0', color: 'var(--color-text-secondary)', fontSize: '13px' }}>
            Loading recordings…
          </div>
        ) : recordings.length === 0 ? (
          <div style={{ padding: '28px 0', color: 'var(--color-text-secondary)', fontSize: '14px' }}>
            You have no saved recordings yet. Click <strong>New recording</strong> to upload or record your first speech.
          </div>
        ) : (
          <div style={{ display: 'grid', gap: '12px', marginTop: '16px' }}>
            {recordings.map((rec) => (
              <div
                key={rec.id}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '16px',
                  padding: '14px 18px',
                  border: '1px solid var(--color-border)',
                  borderRadius: '12px',
                  background: 'var(--color-bg)',
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '12px', minWidth: 0 }}>
                  <div className="audio-icon-holder">
                    <FileAudio size={18} />
                  </div>
                  <div style={{ minWidth: 0 }}>
                    <strong style={{ display: 'block', fontSize: '14px' }}>{rec.title}</strong>
                    <small style={{ color: 'var(--color-text-secondary)', fontSize: '12px' }}>
                      {formatDuration(rec.duration_seconds)} ·{' '}
                      {(rec.file_size_bytes / 1024 / 1024).toFixed(2)} MB · Transcript:{' '}
                      {rec.transcription_status} · Analysis: {rec.analysis_status}
                      {rec.speaking_rate_wpm != null ? ` · ${rec.speaking_rate_wpm.toFixed(0)} WPM` : ''}
                    </small>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={() =>
                      onOpenRecording({
                        id: rec.id,
                        title: rec.title,
                        audioUrl: resolveAudioUrl(rec.audio_url),
                        duration: rec.duration_seconds || 0,
                        fileSize: `${(rec.file_size_bytes / 1024 / 1024).toFixed(2)} MB`,
                        transcript: '',
                        isSample: false,
                        savedDate: new Date(rec.created_at).toLocaleString(),
                        speakerName: profileDisplayName || profileEmail || 'SpeechLab speaker',
                      })
                    }
                  >
                    Open <ArrowRight size={14} />
                  </button>
                  <button
                    type="button"
                    className="btn btn-quiet"
                    disabled={deletingId === rec.id}
                    onClick={() => void handleDelete(rec.id)}
                    aria-label={`Delete ${rec.title}`}
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
