import { supabase, hasSupabaseConfig, supabaseUrl, supabaseAnonKey } from './supabase';
import type { Session, User } from '@supabase/supabase-js';

export interface AuthResponse {
  success: boolean;
  needsVerification?: boolean;
  email?: string;
  session?: Session | null;
  user?: User | null;
  error?: string;
  message?: string;
}

const RESEND_COOLDOWN_SECONDS = 60;
const STORAGE_PREFIX = 'speechlab_auth_';

export function validateEmail(email: string): boolean {
  const re = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;
  return re.test(String(email).trim().toLowerCase());
}

export function validatePassword(password: string): { valid: boolean; message?: string } {
  if (!password || password.length < 6) {
    return { valid: false, message: 'Password must be at least 6 characters long.' };
  }
  return { valid: true };
}

export function getResendCooldownRemaining(email: string): number {
  try {
    const key = `${STORAGE_PREFIX}resend_${email.trim().toLowerCase()}`;
    const timestampStr = localStorage.getItem(key);
    if (!timestampStr) return 0;
    const elapsed = Math.floor((Date.now() - parseInt(timestampStr, 10)) / 1000);
    const remaining = RESEND_COOLDOWN_SECONDS - elapsed;
    return remaining > 0 ? remaining : 0;
  } catch {
    return 0;
  }
}

export function recordResendAttempt(email: string): void {
  try {
    const key = `${STORAGE_PREFIX}resend_${email.trim().toLowerCase()}`;
    localStorage.setItem(key, Date.now().toString());
  } catch {
    // Ignore storage issues
  }
}

function isNetworkOrServerUnreachable(err: unknown): boolean {
  if (!err) return false;
  if (typeof err === 'object') {
    const anyErr = err as { name?: string; message?: string; status?: number; code?: string };
    if (anyErr.name === 'AuthRetryableFetchError') return true;
    if (anyErr.status === 0) return true;
    const msg = (anyErr.message || '').toLowerCase();
    if (
      msg.includes('fetch') ||
      msg.includes('network') ||
      msg.includes('failed to fetch') ||
      msg.includes('enotfound') ||
      msg.includes('abort') ||
      msg.includes('load failed')
    ) {
      return true;
    }
  }
  return false;
}

function getUnreachableServerMessage(): string {
  const urlDisplay = supabaseUrl || 'the configured URL';
  return `Authentication server unreachable at ${urlDisplay}. Please verify your internet connection, confirm that your Supabase project is active, and check VITE_SUPABASE_URL in .env.`;
}

/**
 * Health check endpoint for the Supabase authentication backend
 */
export async function checkAuthHealth(): Promise<{ healthy: boolean; statusText: string; url: string }> {
  const targetUrl = supabaseUrl || '';
  if (!hasSupabaseConfig || !targetUrl) {
    return {
      healthy: false,
      statusText: 'Supabase credentials missing in .env (VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY required).',
      url: targetUrl,
    };
  }

  try {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 4000);
    const res = await fetch(`${targetUrl}/auth/v1/health`, {
      method: 'GET',
      headers: {
        apikey: supabaseAnonKey || '',
      },
      signal: controller.signal,
    });
    clearTimeout(timeoutId);

    if (res.ok) {
      return { healthy: true, statusText: 'Backend authentication service is online and healthy.', url: targetUrl };
    }
    return { healthy: false, statusText: `Backend responded with HTTP status ${res.status}.`, url: targetUrl };
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : String(err);
    return {
      healthy: false,
      statusText: `Backend at ${targetUrl} could not be reached (${msg}). Please verify your VITE_SUPABASE_URL in .env.`,
      url: targetUrl,
    };
  }
}

/**
 * Register a new user with email and password
 */
export async function signUpWithEmail(name: string, email: string, password: string): Promise<AuthResponse> {
  const cleanEmail = email.trim().toLowerCase();
  const cleanName = name.trim();

  if (!cleanName) {
    return { success: false, error: 'Full name is required.' };
  }
  if (!validateEmail(cleanEmail)) {
    return { success: false, error: 'Please enter a valid email address.' };
  }
  const passwordCheck = validatePassword(password);
  if (!passwordCheck.valid) {
    return { success: false, error: passwordCheck.message };
  }

  if (supabase && hasSupabaseConfig) {
    try {
      const { data, error } = await supabase.auth.signUp({
        email: cleanEmail,
        password,
        options: {
          data: {
            display_name: cleanName,
          },
          emailRedirectTo: `${window.location.origin}/app`,
        },
      });

      if (error) {
        if (isNetworkOrServerUnreachable(error)) {
          return { success: false, error: getUnreachableServerMessage() };
        }
        return { success: false, error: error.message };
      }

      // Check if user already exists
      if (data.user && data.user.identities && data.user.identities.length === 0) {
        return {
          success: false,
          error: 'An account with this email address already exists. Please sign in instead.',
        };
      }

      const needsVerification = !data.session || !data.user?.email_confirmed_at;
      recordResendAttempt(cleanEmail);

      return {
        success: true,
        needsVerification,
        email: cleanEmail,
        session: data.session,
        user: data.user,
        message: needsVerification
          ? 'Check your email for a 6-digit verification code to complete your registration.'
          : 'Registration successful!',
      };
    } catch (err: unknown) {
      if (isNetworkOrServerUnreachable(err)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return { success: false, error: err instanceof Error ? err.message : String(err) };
    }
  }

  // Fallback for development environments without Supabase credentials
  return {
    success: false,
    error: 'Supabase authentication is not configured. Please set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in your .env file.',
  };
}

/**
 * Verify a 6-digit email OTP
 */
export async function verifyEmailOtp(
  email: string,
  token: string,
  type: 'signup' | 'email' | 'recovery' = 'signup'
): Promise<AuthResponse> {
  const cleanEmail = email.trim().toLowerCase();
  const cleanToken = token.trim();

  if (!cleanToken || cleanToken.length < 6) {
    return { success: false, error: 'Please enter the complete 6-digit verification code.' };
  }

  if (supabase && hasSupabaseConfig) {
    try {
      const { data, error } = await supabase.auth.verifyOtp({
        email: cleanEmail,
        token: cleanToken,
        type: type === 'recovery' ? 'recovery' : 'signup',
      });

      if (error) {
        if (isNetworkOrServerUnreachable(error)) {
          return { success: false, error: getUnreachableServerMessage() };
        }

        // If 'signup' fails, attempt 'email' token type fallback (used for magic links / passwordless OTP)
        if (type === 'signup') {
          const secondAttempt = await supabase.auth.verifyOtp({
            email: cleanEmail,
            token: cleanToken,
            type: 'email',
          });
          if (!secondAttempt.error && secondAttempt.data.session) {
            return {
              success: true,
              session: secondAttempt.data.session,
              user: secondAttempt.data.user,
              message: 'Account verified successfully!',
            };
          }
        }
        return { success: false, error: error.message || 'Invalid or expired verification code.' };
      }

      return {
        success: true,
        session: data.session,
        user: data.user,
        message: 'Account verified successfully!',
      };
    } catch (err: unknown) {
      if (isNetworkOrServerUnreachable(err)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return { success: false, error: err instanceof Error ? err.message : 'Verification failed. Please try again.' };
    }
  }

  return {
    success: false,
    error: 'Supabase authentication is not configured. Please check your .env file.',
  };
}

/**
 * Resend verification OTP to email with cooldown rate-limiting
 */
export async function resendVerificationOtp(email: string): Promise<AuthResponse> {
  const cleanEmail = email.trim().toLowerCase();

  const remaining = getResendCooldownRemaining(cleanEmail);
  if (remaining > 0) {
    return {
      success: false,
      error: `Please wait ${remaining} second${remaining !== 1 ? 's' : ''} before requesting another code.`,
    };
  }

  if (supabase && hasSupabaseConfig) {
    try {
      const { error } = await supabase.auth.resend({
        type: 'signup',
        email: cleanEmail,
        options: {
          emailRedirectTo: `${window.location.origin}/app`,
        },
      });

      if (error) {
        if (isNetworkOrServerUnreachable(error)) {
          return { success: false, error: getUnreachableServerMessage() };
        }
        return { success: false, error: error.message };
      }

      recordResendAttempt(cleanEmail);
      return {
        success: true,
        message: 'A fresh verification code has been dispatched to your email.',
      };
    } catch (err: unknown) {
      if (isNetworkOrServerUnreachable(err)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return { success: false, error: err instanceof Error ? err.message : 'Failed to resend code.' };
    }
  }

  return {
    success: false,
    error: 'Supabase authentication is not configured. Please check your .env file.',
  };
}

/**
 * Sign in existing user with password or passwordless OTP
 */
export async function signInUser(email: string, password?: string): Promise<AuthResponse> {
  const cleanEmail = email.trim().toLowerCase();

  if (!validateEmail(cleanEmail)) {
    return { success: false, error: 'Please enter a valid email address.' };
  }

  // Password-based sign in
  if (password !== undefined) {
    if (!password) {
      return { success: false, error: 'Please enter your password.' };
    }

    if (supabase && hasSupabaseConfig) {
      try {
        const { data, error } = await supabase.auth.signInWithPassword({
          email: cleanEmail,
          password,
        });

        if (error) {
          if (isNetworkOrServerUnreachable(error)) {
            return {
              success: false,
              error: getUnreachableServerMessage(),
            };
          }

          // Detect unverified email status
          const errLower = error.message.toLowerCase();
          if (errLower.includes('not confirmed') || errLower.includes('unverified') || errLower.includes('confirm your email')) {
            return {
              success: false,
              needsVerification: true,
              email: cleanEmail,
              error: 'Your email address has not been verified yet. Check your inbox for the 6-digit verification code.',
            };
          }
          return { success: false, error: 'Invalid email address or password. Please check your credentials.' };
        }

        return {
          success: true,
          session: data.session,
          user: data.user,
        };
      } catch (err: unknown) {
        if (isNetworkOrServerUnreachable(err)) {
          return {
            success: false,
            error: getUnreachableServerMessage(),
          };
        }
        return { success: false, error: err instanceof Error ? err.message : String(err) };
      }
    }

    return {
      success: false,
      error: 'Supabase authentication is not configured. Please set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in your .env file.',
    };
  }

  // Passwordless Email OTP sign in
  if (supabase && hasSupabaseConfig) {
    try {
      const { error } = await supabase.auth.signInWithOtp({
        email: cleanEmail,
        options: {
          emailRedirectTo: `${window.location.origin}/app`,
        },
      });

      if (error) {
        if (isNetworkOrServerUnreachable(error)) {
          return { success: false, error: getUnreachableServerMessage() };
        }
        return { success: false, error: error.message };
      }

      recordResendAttempt(cleanEmail);
      return {
        success: true,
        needsVerification: true,
        email: cleanEmail,
        message: 'A single-use 6-digit sign-in code has been sent to your email address.',
      };
    } catch (err: unknown) {
      if (isNetworkOrServerUnreachable(err)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return { success: false, error: err instanceof Error ? err.message : 'Failed to send OTP.' };
    }
  }

  return {
    success: false,
    error: 'Supabase authentication is not configured. Please set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in your .env file.',
  };
}

/**
 * Safe Google OAuth login with connection preflight to prevent "This site can't be reached" errors
 */
export async function signInWithGoogleOAuth(): Promise<{ success: boolean; error?: string; url?: string }> {
  if (!supabase || !hasSupabaseConfig) {
    return {
      success: false,
      error: 'Supabase authentication is not configured. Please set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in your .env file.',
    };
  }

  try {
    // Check if Google provider is actually enabled in this Supabase project
    let settingsRes: Response;
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 3500);
    try {
      settingsRes = await fetch(`${supabaseUrl}/auth/v1/settings`, {
        method: 'GET',
        headers: { apikey: supabaseAnonKey || '' },
        signal: controller.signal,
      });
    } catch (err: unknown) {
      if (isNetworkOrServerUnreachable(err)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return {
        success: false,
        error: 'Unable to verify Google Sign-In settings. Please check that Supabase Auth is enabled and reachable.',
      };
    } finally {
      clearTimeout(timeoutId);
    }

    if (!settingsRes.ok) {
      return {
        success: false,
        error: `Unable to verify Google Sign-In settings (HTTP ${settingsRes.status}). Please check your Supabase project configuration.`,
      };
    }

    try {
      const settings = await settingsRes.json();
      if (settings.external && settings.external.google === false) {
        return {
          success: false,
          error: 'Google Sign-In is not enabled yet in your Supabase project. Please use email & password below, or enable Google under Authentication → Providers in your Supabase dashboard.',
        };
      }
    } catch {
      return {
        success: false,
        error: 'Unable to read Google Sign-In settings from Supabase. Please check your project configuration and try again.',
      };
    }

    // Generate OAuth URL with skipBrowserRedirect so we can safely test reachability
    const { data, error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: {
        redirectTo: `${window.location.origin}/app`,
        skipBrowserRedirect: true,
      },
    });

    if (error) {
      if (isNetworkOrServerUnreachable(error)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return { success: false, error: error.message };
    }

    if (!data?.url) {
      return {
        success: false,
        error: 'Unable to initialize Google OAuth session. Please ensure Google provider is enabled in your Supabase dashboard.',
      };
    }

    // Safe to redirect
    window.location.assign(data.url);
    return { success: true, url: data.url };

  } catch (err: unknown) {
    if (isNetworkOrServerUnreachable(err)) {
      return { success: false, error: getUnreachableServerMessage() };
    }
    return { success: false, error: err instanceof Error ? err.message : String(err) };
  }
}

/**
 * Request password recovery email
 */
export async function sendPasswordReset(email: string): Promise<AuthResponse> {
  const cleanEmail = email.trim().toLowerCase();

  if (!validateEmail(cleanEmail)) {
    return { success: false, error: 'Please enter a valid email address.' };
  }

  const remaining = getResendCooldownRemaining(cleanEmail);
  if (remaining > 0) {
    return {
      success: false,
      error: `Please wait ${remaining} seconds before requesting another recovery code.`,
    };
  }

  if (supabase && hasSupabaseConfig) {
    try {
      const { error } = await supabase.auth.resetPasswordForEmail(cleanEmail, {
        redirectTo: `${window.location.origin}/login`,
      });

      if (error) {
        if (isNetworkOrServerUnreachable(error)) {
          return { success: false, error: getUnreachableServerMessage() };
        }
        return { success: false, error: error.message };
      }

      recordResendAttempt(cleanEmail);
      return {
        success: true,
        email: cleanEmail,
        message: 'A password reset link and instructions have been sent to your email.',
      };
    } catch (err: unknown) {
      if (isNetworkOrServerUnreachable(err)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return { success: false, error: err instanceof Error ? err.message : 'Failed to send recovery email.' };
    }
  }

  return {
    success: false,
    error: 'Supabase authentication is not configured. Please check your .env file.',
  };
}

/**
 * Complete password update after OTP or recovery verification
 */
export async function updatePassword(newPassword: string): Promise<AuthResponse> {
  const check = validatePassword(newPassword);
  if (!check.valid) {
    return { success: false, error: check.message };
  }

  if (supabase && hasSupabaseConfig) {
    try {
      const { data, error } = await supabase.auth.updateUser({
        password: newPassword,
      });

      if (error) {
        if (isNetworkOrServerUnreachable(error)) {
          return { success: false, error: getUnreachableServerMessage() };
        }
        return { success: false, error: error.message };
      }

      return {
        success: true,
        user: data.user,
        message: 'Your password has been successfully updated.',
      };
    } catch (err: unknown) {
      if (isNetworkOrServerUnreachable(err)) {
        return { success: false, error: getUnreachableServerMessage() };
      }
      return { success: false, error: err instanceof Error ? err.message : 'Password update failed.' };
    }
  }

  return {
    success: false,
    error: 'Supabase authentication is not configured. Please check your .env file.',
  };
}

/**
 * Sign out user and terminate session
 */
export async function signOutUser(): Promise<void> {
  if (supabase) {
    try {
      await supabase.auth.signOut();
    } catch {
      // Ignore network errors during sign out
    }
  }
}

export interface UserProfileData {
  id: string;
  display_name: string;
  email: string;
  avatar_url?: string;
  avatar_path?: string | null;
  avatar_removed?: boolean;
  onboarding_completed: boolean;
  primary_goal: string | null;
  selected_contexts: string[];
  experience_level: string | null;
  coaching_priorities: string[];
  feedback_style: string | null;
  detail_level: string | null;
  practice_frequency: string | null;
  upcoming_event_date: string | null;
  personal_goal: string | null;
}

/**
 * Builds a user profile synchronously from the user object and Google metadata.
 */
export function buildProfileFromUser(user: User): UserProfileData {
  const meta = user.user_metadata || {};
  const email = user.email || (typeof meta.email === 'string' ? meta.email : '') || '';

  const googleName =
    (typeof meta.full_name === 'string' && meta.full_name.trim()) ||
    (typeof meta.name === 'string' && meta.name.trim()) ||
    (typeof meta.display_name === 'string' && meta.display_name.trim()) ||
    '';

  const fallbackName = googleName || (email ? email.split('@')[0] : 'SpeechLab speaker');
  const avatarUrl =
    (typeof meta.avatar_url === 'string' && meta.avatar_url) ||
    (typeof meta.picture === 'string' && meta.picture) ||
    undefined;

  return {
    id: user.id,
    display_name: fallbackName,
    email: email,
    avatar_url: avatarUrl,
    avatar_path: null,
    avatar_removed: false,
    onboarding_completed: true,
    primary_goal: 'Clearer pacing in presentations',
    selected_contexts: ['University'],
    experience_level: 'Intermediate',
    coaching_priorities: ['Pacing', 'Pauses'],
    feedback_style: 'Balanced',
    detail_level: 'Prioritized',
    practice_frequency: 'Weekly',
    upcoming_event_date: null,
    personal_goal: null,
  };
}

/**
 * Retrieves or builds a complete user profile using Google/OAuth metadata and Supabase DB
 */
export async function fetchOrCreateUserProfile(user: User): Promise<UserProfileData> {
  const baseProfile = buildProfileFromUser(user);
  const meta = user.user_metadata || {};
  const googleName =
    (typeof meta.full_name === 'string' && meta.full_name.trim()) ||
    (typeof meta.name === 'string' && meta.name.trim()) ||
    (typeof meta.display_name === 'string' && meta.display_name.trim()) ||
    '';

  if (!supabase || !hasSupabaseConfig) {
    return baseProfile;
  }

  try {
    // Timeout network query after 2.5 seconds to prevent hanging
    const queryPromise = supabase
      .from('user_profiles')
      .select('*')
      .eq('id', user.id)
      .maybeSingle();

    const timeoutPromise = new Promise<{ data: null; error: { message: string } }>((resolve) =>
      setTimeout(() => resolve({ data: null, error: { message: 'Profile query timed out' } }), 2500)
    );

    const { data, error } = await Promise.race([queryPromise, timeoutPromise]);

    if (!error && data) {
      const avatarPath = typeof data.avatar_path === 'string' ? data.avatar_path : null;
      const avatarRemoved = data.avatar_removed === true;
      let avatarUrl = avatarRemoved ? undefined : baseProfile.avatar_url;

      if (avatarPath) {
        const { data: signedImage, error: signedImageError } = await supabase.storage
          .from(PROFILE_PHOTO_BUCKET)
          .createSignedUrl(avatarPath, 60 * 60);
        if (signedImageError) {
          console.warn('Unable to load the saved profile photo:', signedImageError.message);
        } else {
          avatarUrl = addAvatarCacheBuster(signedImage.signedUrl);
        }
      }

      if (googleName && (!data.display_name || data.display_name === baseProfile.email.split('@')[0])) {
        try {
          await supabase
            .from('user_profiles')
            .update({ display_name: googleName, updated_at: new Date().toISOString() })
            .eq('id', user.id);
          data.display_name = googleName;
        } catch {
          // Ignore write errors if restricted
        }
      }

      return {
        ...baseProfile,
        display_name: (data.display_name && data.display_name.trim()) ? data.display_name : baseProfile.display_name,
        avatar_url: avatarUrl,
        avatar_path: avatarPath,
        avatar_removed: avatarRemoved,
        onboarding_completed: data.onboarding_completed ?? true,
        primary_goal: data.primary_goal ?? baseProfile.primary_goal,
        selected_contexts: Array.isArray(data.selected_contexts) ? data.selected_contexts : baseProfile.selected_contexts,
        experience_level: data.experience_level ?? baseProfile.experience_level,
        coaching_priorities: Array.isArray(data.coaching_priorities) ? data.coaching_priorities : baseProfile.coaching_priorities,
        feedback_style: data.feedback_style ?? baseProfile.feedback_style,
        detail_level: data.detail_level ?? baseProfile.detail_level,
        practice_frequency: data.practice_frequency ?? baseProfile.practice_frequency,
        upcoming_event_date: data.upcoming_event_date ?? null,
        personal_goal: data.personal_goal ?? null,
      };
    }

    if (!error && !data) {
      // Ensure a single profile row exists via idempotent upsert (never duplicates)
      await supabase.from('user_profiles').upsert(
        {
          id: user.id,
          email: baseProfile.email,
          display_name: baseProfile.display_name,
          updated_at: new Date().toISOString(),
        },
        { onConflict: 'id', ignoreDuplicates: true }
      );
    }
  } catch {
    // Fall back to baseProfile from Google metadata if anything fails
  }

  return baseProfile;
}

const PROFILE_PHOTO_BUCKET = 'avatars';
const PROFILE_PHOTO_MIME_TYPES: Record<string, string> = {
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  png: 'image/png',
  webp: 'image/webp',
};

function addAvatarCacheBuster(signedUrl: string): string {
  const separator = signedUrl.includes('?') ? '&' : '?';
  return `${signedUrl}${separator}t=${Date.now()}`;
}

export async function validateProfilePhoto(file: File): Promise<string | null> {
  if (file.size > 5 * 1024 * 1024) {
    return 'Choose an image that is 5 MB or smaller.';
  }

  const extension = file.name.split('.').pop()?.toLowerCase() || '';
  const expectedMimeType = PROFILE_PHOTO_MIME_TYPES[extension];
  if (!expectedMimeType || (file.type && file.type !== expectedMimeType)) {
    return 'Choose a JPG, JPEG, PNG, or WEBP image.';
  }

  let header: Uint8Array;
  try {
    header = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  } catch {
    return 'The selected image could not be read.';
  }

  const isJpeg = header[0] === 0xff && header[1] === 0xd8 && header[2] === 0xff;
  const isPng =
    header[0] === 0x89 &&
    header[1] === 0x50 &&
    header[2] === 0x4e &&
    header[3] === 0x47 &&
    header[4] === 0x0d &&
    header[5] === 0x0a &&
    header[6] === 0x1a &&
    header[7] === 0x0a;
  const isWebp =
    header[0] === 0x52 &&
    header[1] === 0x49 &&
    header[2] === 0x46 &&
    header[3] === 0x46 &&
    header[8] === 0x57 &&
    header[9] === 0x45 &&
    header[10] === 0x42 &&
    header[11] === 0x50;
  const validContent =
    expectedMimeType === 'image/jpeg' ? isJpeg :
    expectedMimeType === 'image/png' ? isPng :
    isWebp;
  if (!validContent) {
    return 'The selected file does not appear to be a valid JPG, PNG, or WEBP image.';
  }

  return null;
}

async function getCurrentProfileUser(userId: string): Promise<User> {
  if (!supabase || !hasSupabaseConfig) {
    throw new Error('Profile photo storage is not configured. Check the Supabase connection.');
  }

  const { data, error } = await supabase.auth.getUser();
  if (error || !data.user) {
    throw new Error(error?.message || 'Sign in again before changing your profile photo.');
  }
  if (data.user.id !== userId) {
    throw new Error('You can only manage your own profile photo.');
  }
  return data.user;
}

export async function uploadProfilePhoto(
  userId: string,
  file: File,
): Promise<{ avatarPath: string; avatarUrl: string; warning?: string }> {
  const validationError = await validateProfilePhoto(file);
  if (validationError) throw new Error(validationError);

  await getCurrentProfileUser(userId);
  if (!supabase) {
    throw new Error('Profile photo storage is not configured. Check the Supabase connection.');
  }

  const { data: profile, error: profileError } = await supabase
    .from('user_profiles')
    .select('avatar_path')
    .eq('id', userId)
    .maybeSingle();
  if (profileError) throw new Error(`Could not load your profile: ${profileError.message}`);

  const extension = file.name.split('.').pop()?.toLowerCase() || '';
  const contentType = PROFILE_PHOTO_MIME_TYPES[extension];
  const avatarPath = `${userId}/avatar.${extension}`;
  const { error: uploadError } = await supabase.storage
    .from(PROFILE_PHOTO_BUCKET)
    .upload(avatarPath, file, { contentType, upsert: true });
  if (uploadError) throw new Error(`Photo upload failed: ${uploadError.message}`);

  const { data: signedImage, error: signedImageError } = await supabase.storage
    .from(PROFILE_PHOTO_BUCKET)
    .createSignedUrl(avatarPath, 60 * 60);
  if (signedImageError) {
    let cleanupNote = '';
    if (profile?.avatar_path !== avatarPath) {
      const { error: cleanupError } = await supabase.storage.from(PROFILE_PHOTO_BUCKET).remove([avatarPath]);
      cleanupNote = cleanupError ? ` Cleanup also failed: ${cleanupError.message}` : '';
    }
    throw new Error(`Could not prepare the uploaded photo: ${signedImageError.message}.${cleanupNote}`);
  }

  const { data: updatedProfile, error: updateError } = await supabase
    .from('user_profiles')
    .upsert({
      id: userId,
      avatar_path: avatarPath,
    }, { onConflict: 'id' })
    .select('id')
    .maybeSingle();
  if (updateError || !updatedProfile) {
    let cleanupNote = '';
    if (profile?.avatar_path !== avatarPath) {
      const { error: cleanupError } = await supabase.storage.from(PROFILE_PHOTO_BUCKET).remove([avatarPath]);
      cleanupNote = cleanupError ? ` Cleanup also failed: ${cleanupError.message}` : '';
    }
    const updateMessage = updateError?.message || 'No profile row was updated.';
    throw new Error(`Could not save your profile photo: ${updateMessage}.${cleanupNote}`);
  }

  let warning: string | undefined;
  if (profile?.avatar_path && profile.avatar_path !== avatarPath) {
    const { error: removeError } = await supabase.storage
      .from(PROFILE_PHOTO_BUCKET)
      .remove([profile.avatar_path]);
    if (removeError) warning = `The new photo was saved, but the previous file could not be removed: ${removeError.message}`;
  }

  return { avatarPath, avatarUrl: addAvatarCacheBuster(signedImage.signedUrl), warning };
}

export async function removeProfilePhoto(
  userId: string,
): Promise<{ warning?: string }> {
  await getCurrentProfileUser(userId);
  if (!supabase) {
    throw new Error('Profile photo storage is not configured. Check the Supabase connection.');
  }

  const { data: profile, error: profileError } = await supabase
    .from('user_profiles')
    .select('avatar_path')
    .eq('id', userId)
    .maybeSingle();
  if (profileError) throw new Error(`Could not load your profile: ${profileError.message}`);
  if (!profile) throw new Error('Your profile could not be found. Sign out and sign in again.');

  const { data: updatedProfile, error: updateError } = await supabase
    .from('user_profiles')
    .update({
      avatar_path: null,
      avatar_removed: true,
      updated_at: new Date().toISOString(),
    })
    .eq('id', userId)
    .select('id')
    .maybeSingle();
  if (updateError || !updatedProfile) {
    throw new Error(`Could not remove your profile photo: ${updateError?.message || 'No profile row was updated.'}`);
  }

  if (profile.avatar_path) {
    const { error: removeError } = await supabase.storage
      .from(PROFILE_PHOTO_BUCKET)
      .remove([profile.avatar_path]);
    if (removeError) {
      return { warning: `Your photo was removed from your profile, but its stored file could not be deleted: ${removeError.message}` };
    }
  }

  return {};
}
