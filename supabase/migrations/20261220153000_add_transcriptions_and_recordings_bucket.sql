/*
# Add SpeechLab transcriptions table and private recordings storage bucket

Additive migration — preserves all existing tables and RLS policies.
1. Adds `public.transcriptions` for faster-whisper transcripts, detected language,
   and structured segment/word timestamps linked 1:1 with `public.recordings`.
2. Creates a private `recordings` storage bucket scoped per authenticated user.
*/

CREATE TABLE IF NOT EXISTS public.transcriptions (
  recording_id uuid PRIMARY KEY REFERENCES public.recordings(id) ON DELETE CASCADE,
  user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  status text NOT NULL DEFAULT 'pending',
  language text,
  language_probability numeric,
  model_name text,
  duration_seconds numeric,
  text text NOT NULL DEFAULT '',
  word_count integer NOT NULL DEFAULT 0,
  segments jsonb NOT NULL DEFAULT '[]'::jsonb,
  error_message text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.transcriptions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own transcriptions" ON public.transcriptions;
CREATE POLICY "Users can view own transcriptions"
  ON public.transcriptions FOR SELECT TO authenticated
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can insert own transcriptions" ON public.transcriptions;
CREATE POLICY "Users can insert own transcriptions"
  ON public.transcriptions FOR INSERT TO authenticated
  WITH CHECK (
    auth.uid() = user_id
    AND EXISTS (
      SELECT 1 FROM public.recordings r
      WHERE r.id = transcriptions.recording_id AND r.user_id = auth.uid()
    )
  );

DROP POLICY IF EXISTS "Users can update own transcriptions" ON public.transcriptions;
CREATE POLICY "Users can update own transcriptions"
  ON public.transcriptions FOR UPDATE TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can delete own transcriptions" ON public.transcriptions;
CREATE POLICY "Users can delete own transcriptions"
  ON public.transcriptions FOR DELETE TO authenticated
  USING (auth.uid() = user_id);

CREATE INDEX IF NOT EXISTS transcriptions_user_updated_idx
  ON public.transcriptions(user_id, updated_at DESC);

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES (
  'recordings',
  'recordings',
  false,
  52428800,
  ARRAY['audio/wav', 'audio/x-wav', 'audio/mpeg', 'audio/mp4', 'audio/x-m4a', 'audio/flac', 'audio/ogg', 'audio/webm']
)
ON CONFLICT (id) DO UPDATE
SET public = false,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

DROP POLICY IF EXISTS "Users can view own recordings audio" ON storage.objects;
CREATE POLICY "Users can view own recordings audio"
  ON storage.objects FOR SELECT TO authenticated
  USING (
    bucket_id = 'recordings'
    AND (storage.foldername(name))[1] = auth.uid()::text
  );

DROP POLICY IF EXISTS "Users can upload own recordings audio" ON storage.objects;
CREATE POLICY "Users can upload own recordings audio"
  ON storage.objects FOR INSERT TO authenticated
  WITH CHECK (
    bucket_id = 'recordings'
    AND (storage.foldername(name))[1] = auth.uid()::text
  );

DROP POLICY IF EXISTS "Users can delete own recordings audio" ON storage.objects;
CREATE POLICY "Users can delete own recordings audio"
  ON storage.objects FOR DELETE TO authenticated
  USING (
    bucket_id = 'recordings'
    AND (storage.foldername(name))[1] = auth.uid()::text
  );
