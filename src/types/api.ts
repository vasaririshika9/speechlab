export interface ApiErrorBody {
  error?: {
    code: string;
    message: string;
  };
  detail?: string;
}

export interface UploadRecordingResponse {
  id: string;
  title: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  duration_seconds: number | null;
  sample_rate: number | null;
  channels: number | null;
  upload_status: string;
  created_at: string;
  audio_url: string;
  message: string;
}

export interface RecordingSummary {
  id: string;
  user_id: string;
  title: string;
  filename: string;
  content_type: string;
  file_size_bytes: number;
  duration_seconds: number | null;
  sample_rate: number | null;
  channels: number | null;
  upload_status: string;
  transcription_status: string;
  analysis_status: string;
  language: string | null;
  word_count: number | null;
  speaking_rate_wpm: number | null;
  created_at: string;
  updated_at: string;
  audio_url: string;
  is_reference: boolean;
}

export interface RecordingDetail extends RecordingSummary {
  transcript: string;
  waveform_peaks: number[];
}

export interface RecordingListResponse {
  items: RecordingSummary[];
  total: number;
}

export interface WordTimestamp {
  word: string;
  start: number;
  end: number;
  probability: number | null;
}

export interface TranscriptSegment {
  id: number;
  start: number;
  end: number;
  text: string;
  words: WordTimestamp[];
  avg_logprob: number | null;
  no_speech_prob: number | null;
}

export interface TranscriptionResponse {
  recording_id: string;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  language: string | null;
  language_probability: number | null;
  model_name: string | null;
  duration_seconds: number | null;
  text: string;
  word_count: number;
  segments: TranscriptSegment[];
  error_message: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface TranscriptSearchMatch {
  segment_id: number;
  text: string;
  start: number;
  end: number;
  time_range: string;
}

export interface TranscriptSearchResponse {
  recording_id: string;
  query: string;
  matches: TranscriptSearchMatch[];
  total_matches: number;
}

export interface PauseEvent {
  start: number;
  end: number;
  duration: number;
  kind: 'silence' | 'transcript_gap';
}

export interface GroundedFinding {
  id: string;
  category: string;
  title: string;
  time_range: string;
  start: number;
  end: number;
  observed_value: string;
  expected_range: string | null;
  severity: 'priority' | 'moderate' | 'info';
  detail: string;
  exercise: string;
  detection_method: string;
}

export interface FeaturePoint {
  time: number;
  value: number;
}

export interface AnalysisResponse {
  id: string;
  recording_id: string;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  pipeline_version: string;
  metadata: {
    duration_seconds: number;
    sample_rate: number | null;
    channels: number | null;
    format: string | null;
    file_size_bytes: number;
    rms_energy: number | null;
    peak_amplitude: number | null;
    silence_ratio: number | null;
  };
  metrics: {
    duration_seconds: number;
    word_count: number;
    speaking_rate_wpm: number | null;
    filler_count: number;
    filler_rate_per_min: number | null;
    filler_words_found: Record<string, number>;
    pause_count: number;
    long_pause_count: number;
    long_pauses_per_min: number | null;
    avg_long_pause_seconds: number | null;
    longest_pause_seconds: number | null;
    pitch_mean_hz: number | null;
    pitch_std_hz: number | null;
    pitch_min_hz: number | null;
    pitch_max_hz: number | null;
    energy_mean: number | null;
    energy_std: number | null;
    silence_ratio: number | null;
  };
  pauses: PauseEvent[];
  findings: GroundedFinding[];
  waveform_peaks: number[];
  energy_contour: FeaturePoint[];
  rate_contour: FeaturePoint[];
  pitch_contour: FeaturePoint[];
  error_message: string | null;
  created_at: string | null;
  completed_at: string | null;
}

export interface DashboardHistoryPoint {
  recording_id: string;
  title: string;
  date: string;
  value: number;
}

export interface DashboardMetricsResponse {
  total_recordings: number;
  completed_transcriptions: number;
  completed_analyses: number;
  latest_wpm: number | null;
  latest_filler_rate: number | null;
  latest_recording_title: string | null;
  pace_history: DashboardHistoryPoint[];
  pause_frequency_history: DashboardHistoryPoint[];
  pause_duration_history: DashboardHistoryPoint[];
}
