import { supabase } from '@/lib/supabase';
import type {
  AnalysisResponse,
  ApiErrorBody,
  DashboardMetricsResponse,
  RecordingDetail,
  RecordingListResponse,
  TranscriptionResponse,
  TranscriptSearchResponse,
  UploadRecordingResponse,
} from '@/types/api';

const rawBaseUrl = (import.meta.env.VITE_API_BASE_URL || '').trim();
export const API_BASE_URL = rawBaseUrl
  ? rawBaseUrl.replace(/\/+$/, '')
  : import.meta.env.DEV
  ? 'http://127.0.0.1:8000'
  : 'https://speechlab.onrender.com';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = 'api_error') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function getAccessToken(): Promise<string | null> {
  if (!supabase) return null;
  try {
    const { data } = await supabase.auth.getSession();
    return data?.session?.access_token ?? null;
  } catch {
    return null;
  }
}

async function parseErrorMessage(response: Response): Promise<{ message: string; code: string }> {
  try {
    const body = (await response.json()) as ApiErrorBody;
    if (body?.error?.message) {
      return { message: body.error.message, code: body.error.code || 'api_error' };
    }
    if (typeof body?.detail === 'string') {
      return { message: body.detail, code: 'http_error' };
    }
  } catch {
    // Non-JSON error body
  }
  return {
    message: `Request failed with status ${response.status}`,
    code: 'http_error',
  };
}

async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const headers = new Headers(init.headers);
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers,
  });

  if (!response.ok) {
    const { message, code } = await parseErrorMessage(response);
    throw new ApiError(message, response.status, code);
  }

  return (await response.json()) as T;
}

export function resolveAudioUrl(relativeOrFullUrl: string): string {
  if (relativeOrFullUrl.startsWith('http') || relativeOrFullUrl.startsWith('blob:')) {
    return relativeOrFullUrl;
  }
  return `${API_BASE_URL}${relativeOrFullUrl.startsWith('/') ? '' : '/'}${relativeOrFullUrl}`;
}

export async function checkBackendHealth(): Promise<{ healthy: boolean; service?: string }> {
  try {
    const data = await apiRequest<{ status: string; service: string }>('/api/v1/health');
    return { healthy: data.status === 'ok', service: data.service };
  } catch {
    return { healthy: false };
  }
}

export async function uploadRecording(
  file: File,
  options: {
    title?: string;
    transcript?: string;
    isReference?: boolean;
    onProgress?: (percent: number) => void;
  } = {}
): Promise<UploadRecordingResponse> {
  const token = await getAccessToken();
  const formData = new FormData();
  formData.append('file', file);
  if (options.title) formData.append('title', options.title);
  if (options.transcript) formData.append('transcript', options.transcript);
  if (options.isReference) formData.append('is_reference', 'true');

  return new Promise<UploadRecordingResponse>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE_URL}/api/v1/upload`);
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && options.onProgress) {
        options.onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as UploadRecordingResponse);
        } catch {
          reject(new ApiError('Invalid JSON response from upload endpoint.', xhr.status));
        }
      } else {
        try {
          const parsed = JSON.parse(xhr.responseText) as ApiErrorBody;
          reject(
            new ApiError(
              parsed?.error?.message || parsed?.detail || `Upload failed (${xhr.status})`,
              xhr.status,
              parsed?.error?.code || 'upload_error'
            )
          );
        } catch {
          reject(new ApiError(`Upload failed with status ${xhr.status}`, xhr.status, 'upload_error'));
        }
      }
    };

    xhr.onerror = () => {
      reject(new ApiError('Network error while uploading audio to SpeechLab backend.', 0, 'network_error'));
    };

    xhr.send(formData);
  });
}

export async function listRecordings(): Promise<RecordingListResponse> {
  return apiRequest<RecordingListResponse>('/api/v1/recordings');
}

export async function getRecording(recordingId: string): Promise<RecordingDetail> {
  return apiRequest<RecordingDetail>(`/api/v1/recordings/${encodeURIComponent(recordingId)}`);
}

export async function deleteRecording(recordingId: string): Promise<void> {
  await apiRequest<{ deleted: boolean }>(`/api/v1/recordings/${encodeURIComponent(recordingId)}`, {
    method: 'DELETE',
  });
}

export async function getDashboardMetrics(): Promise<DashboardMetricsResponse> {
  return apiRequest<DashboardMetricsResponse>('/api/v1/recordings/dashboard');
}

export async function startTranscription(
  recordingId: string,
  options: { language?: string; wordTimestamps?: boolean; runAnalysis?: boolean } = {}
): Promise<TranscriptionResponse> {
  return apiRequest<TranscriptionResponse>(
    `/api/v1/transcriptions/${encodeURIComponent(recordingId)}`,
    {
      method: 'POST',
      body: JSON.stringify({
        language: options.language || null,
        word_timestamps: options.wordTimestamps ?? true,
        run_analysis: options.runAnalysis ?? true,
      }),
    }
  );
}

export async function getTranscription(recordingId: string): Promise<TranscriptionResponse> {
  return apiRequest<TranscriptionResponse>(
    `/api/v1/recordings/${encodeURIComponent(recordingId)}/transcription`
  );
}

export async function searchTranscription(
  recordingId: string,
  query: string
): Promise<TranscriptSearchResponse> {
  return apiRequest<TranscriptSearchResponse>(
    `/api/v1/recordings/${encodeURIComponent(recordingId)}/transcription/search?q=${encodeURIComponent(query)}`
  );
}

export async function runAnalysis(recordingId: string): Promise<AnalysisResponse> {
  return apiRequest<AnalysisResponse>(
    `/api/v1/recordings/${encodeURIComponent(recordingId)}/analyze`,
    { method: 'POST' }
  );
}

export async function getAnalysis(recordingId: string): Promise<AnalysisResponse> {
  return apiRequest<AnalysisResponse>(
    `/api/v1/recordings/${encodeURIComponent(recordingId)}/analysis`
  );
}
