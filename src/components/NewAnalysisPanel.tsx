import { useRef, useState, type ChangeEvent } from 'react';
import {
  AlertCircle,
  ArrowRight,
  Mic,
  RotateCcw,
  Square,
  Upload,
} from 'lucide-react';
import {
  resolveAudioUrl,
  runAnalysis,
  startTranscription,
  uploadRecording,
} from '@/lib/api';

type AnalysisMode = 'reference' | 'rubric';

export interface NewAnalysisPanelProps {
  profileDisplayName: string;
  profileEmail: string;
  onRecordingReady: (rec: {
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

export function NewAnalysisPanel({
  profileDisplayName,
  profileEmail,
  onRecordingReady,
}: NewAnalysisPanelProps) {
  const [mode, setMode] = useState<'record' | 'upload'>('upload');
  const [isRecording, setIsRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
  const [audioBlobUrl, setAudioBlobUrl] = useState<string | null>(null);
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [transcript, setTranscript] = useState('');
  const [comparisonType, setComparisonType] = useState<AnalysisMode>('rubric');
  const [autoTranscribe, setAutoTranscribe] = useState(true);
  const [isProcessing, setIsProcessing] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [statusLabel, setStatusLabel] = useState<string>('');
  const [error, setError] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  const formatTimer = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m}:${s < 10 ? '0' : ''}${s}`;
  };

  const startLiveRecording = async () => {
    setError(null);
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError('Microphone recording is not supported in this browser. Use Upload audio instead.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data);
      };

      mediaRecorder.onstop = () => {
        const mime = mediaRecorder.mimeType || 'audio/webm';
        const blob = new Blob(audioChunksRef.current, { type: mime });
        setRecordedBlob(blob);
        setAudioBlobUrl(URL.createObjectURL(blob));
        stream.getTracks().forEach((track) => track.stop());
      };

      mediaRecorder.start();
      setIsRecording(true);
      setRecordSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecordSeconds((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      setError(
        err instanceof Error
          ? `Microphone access failed: ${err.message}`
          : 'Microphone permission was denied. Allow microphone access or upload an audio file.'
      );
    }
  };

  const stopLiveRecording = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
    }
    if (timerRef.current) clearInterval(timerRef.current);
    setIsRecording(false);
  };

  const handleFileUpload = (e: ChangeEvent<HTMLInputElement>) => {
    setError(null);
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      setUploadedFile(file);
      if (!title) {
        setTitle(file.name.replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' '));
      }
    }
  };

  const submitToBackend = async () => {
    setError(null);
    let fileToUpload: File | null = null;

    if (mode === 'upload') {
      fileToUpload = uploadedFile;
    } else if (recordedBlob) {
      const ext = recordedBlob.type.includes('ogg') ? 'ogg' : 'webm';
      fileToUpload = new File([recordedBlob], `recording-${Date.now()}.${ext}`, {
        type: recordedBlob.type || 'audio/webm',
      });
    }

    if (!fileToUpload) {
      setError('Please select or record an audio file before starting analysis.');
      return;
    }

    setIsProcessing(true);
    setUploadProgress(0);
    setStatusLabel('Uploading audio to SpeechLab backend…');

    try {
      const uploaded = await uploadRecording(fileToUpload, {
        title: title.trim() || undefined,
        transcript: transcript.trim() || undefined,
        isReference: comparisonType === 'reference',
        onProgress: (pct) => setUploadProgress(pct),
      });

      setStatusLabel('Running acoustic analysis…');
      await runAnalysis(uploaded.id);

      if (autoTranscribe) {
        setStatusLabel('Queuing faster-whisper transcription…');
        try {
          await startTranscription(uploaded.id, {
            wordTimestamps: true,
            runAnalysis: true,
          });
        } catch (trErr) {
          console.warn('Could not auto-start transcription:', trErr);
        }
      }

      onRecordingReady({
        id: uploaded.id,
        title: uploaded.title,
        audioUrl: resolveAudioUrl(uploaded.audio_url),
        duration: uploaded.duration_seconds || Math.max(recordSeconds, 0),
        fileSize: `${(uploaded.file_size_bytes / 1024 / 1024).toFixed(2)} MB`,
        transcript: transcript.trim(),
        isSample: false,
        savedDate: new Date(uploaded.created_at).toLocaleString(),
        speakerName: profileDisplayName || profileEmail || 'SpeechLab speaker',
      });
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Upload or analysis failed. Ensure the FastAPI backend is running.'
      );
    } finally {
      setIsProcessing(false);
      setStatusLabel('');
    }
  };

  return (
    <div className="new-analysis-content">
      <div className="recording-header-block">
        <div className="section-kicker">RECORDING WORKSPACE</div>
        <h2>Make your next take.</h2>
        <p>
          Capture or upload real audio. SpeechLab validates the file, stores it securely, extracts
          acoustic evidence, and runs faster-whisper transcription on the backend.
        </p>
      </div>

      {error && (
        <div className="auth-backend-alert" role="alert" style={{ maxWidth: '680px', margin: '0 auto 20px' }}>
          <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
          <div>
            <strong>Action failed</strong>
            <p style={{ margin: '4px 0 0', fontSize: '12px' }}>{error}</p>
          </div>
        </div>
      )}

      <div className="pill-segmented-control">
        <button
          type="button"
          className={`pill-segment-btn ${mode === 'record' ? 'active' : ''}`}
          onClick={() => {
            setMode('record');
            setError(null);
          }}
        >
          <Mic size={15} /> Record speech
        </button>
        <button
          type="button"
          className={`pill-segment-btn ${mode === 'upload' ? 'active' : ''}`}
          onClick={() => {
            setMode('upload');
            setError(null);
          }}
        >
          <Upload size={15} /> Upload audio
        </button>
      </div>

      {mode === 'record' && (
        <div className="recording-center-card">
          <div className={`mic-circle-holder ${isRecording ? 'is-recording' : ''}`}>
            <Mic size={30} />
          </div>

          <h3>
            {isRecording
              ? 'Recording your speech...'
              : audioBlobUrl
              ? 'Take recorded'
              : 'Ready when you are'}
          </h3>
          <div className="recording-timer-display">{formatTimer(recordSeconds)}</div>

          <p className="recording-instruction-text">
            Microphone access starts only when you click Start recording. Replay or discard before
            uploading to the backend.
          </p>

          {audioBlobUrl ? (
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '16px', width: '100%' }}>
              <audio controls src={audioBlobUrl} style={{ width: '100%', maxWidth: '380px' }} />
              {isProcessing && (
                <div style={{ width: '100%', maxWidth: '380px', fontSize: '12px', color: 'var(--color-text-secondary)' }}>
                  <div>{statusLabel} ({uploadProgress}%)</div>
                  <div style={{ height: '6px', background: 'var(--color-border)', borderRadius: '999px', marginTop: '6px', overflow: 'hidden' }}>
                    <div style={{ width: `${uploadProgress}%`, height: '100%', background: 'var(--color-primary)' }} />
                  </div>
                </div>
              )}
              <div style={{ display: 'flex', gap: '12px' }}>
                <button
                  type="button"
                  className="btn btn-outline"
                  disabled={isProcessing}
                  onClick={() => {
                    setAudioBlobUrl(null);
                    setRecordedBlob(null);
                    setRecordSeconds(0);
                  }}
                >
                  <RotateCcw size={15} /> Discard & re-record
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void submitToBackend()}
                  disabled={isProcessing}
                >
                  {isProcessing ? 'Processing…' : 'Upload & analyse'} <ArrowRight size={15} />
                </button>
              </div>
            </div>
          ) : isRecording ? (
            <button type="button" className="start-record-btn recording" onClick={stopLiveRecording}>
              <Square size={16} fill="white" /> Stop recording
            </button>
          ) : (
            <button type="button" className="start-record-btn" onClick={() => void startLiveRecording()}>
              <Mic size={16} /> Start recording
            </button>
          )}
        </div>
      )}

      {mode === 'upload' && (
        <div className="upload-card-container">
          <label className="upload-dropzone">
            <input
              type="file"
              accept=".wav,.mp3,.m4a,.flac,.ogg,.webm,audio/*"
              onChange={handleFileUpload}
              style={{ display: 'none' }}
            />
            <Upload size={28} />
            <strong>{uploadedFile ? uploadedFile.name : 'Drop audio here or browse file'}</strong>
            <span>
              {uploadedFile
                ? `${(uploadedFile.size / 1024 / 1024).toFixed(2)} MB · Ready to upload`
                : 'WAV, MP3, M4A, FLAC, OGG, or WEBM up to 50 MB'}
            </span>
          </label>

          <div>
            <label style={{ display: 'block', fontSize: '13px', fontWeight: '600', marginBottom: '8px' }}>
              Recording title (optional)
            </label>
            <input
              type="text"
              className="form-input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Product pitch practice take 2"
            />
          </div>

          <div>
            <label style={{ display: 'block', fontSize: '13px', fontWeight: '600', marginBottom: '8px' }}>
              Reference transcript (optional — otherwise generated by faster-whisper)
            </label>
            <textarea
              className="transcript-area"
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder="Optionally paste a transcript to measure speaking rate and filler words immediately…"
            />
          </div>

          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px' }}>
            <div style={{ display: 'flex', gap: '10px' }}>
              <button
                type="button"
                className={`btn ${comparisonType === 'rubric' ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setComparisonType('rubric')}
              >
                Rubric-based analysis
              </button>
              <button
                type="button"
                className={`btn ${comparisonType === 'reference' ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setComparisonType('reference')}
              >
                Reference recording
              </button>
            </div>

            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={autoTranscribe}
                onChange={(e) => setAutoTranscribe(e.target.checked)}
              />
              Auto-run faster-whisper transcription
            </label>
          </div>

          {isProcessing && (
            <div style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
              <div>{statusLabel} ({uploadProgress}%)</div>
              <div style={{ height: '6px', background: 'var(--color-border)', borderRadius: '999px', marginTop: '6px', overflow: 'hidden' }}>
                <div style={{ width: `${uploadProgress}%`, height: '100%', background: 'var(--color-primary)' }} />
              </div>
            </div>
          )}

          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              borderTop: '1px solid var(--color-border)',
              paddingTop: '20px',
            }}
          >
            <span style={{ fontSize: '12px', color: 'var(--color-text-secondary)' }}>
              Real backend pipeline: validate → extract metadata → analyse → transcribe
            </span>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => void submitToBackend()}
              disabled={!uploadedFile || isProcessing}
            >
              {isProcessing ? 'Processing…' : 'Upload & analyse'} <ArrowRight size={15} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
