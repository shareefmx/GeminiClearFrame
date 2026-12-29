export interface LocalPreferences {
  retentionHours: number;
  maxImageMb: number;
  maxVideoMb: number;
}

const PREFS_KEY = 'provenancedesk.preferences';

export const DEFAULT_PREFERENCES: LocalPreferences = {
  retentionHours: 24,
  maxImageMb: 25,
  maxVideoMb: 500,
};

export function loadPreferences(): LocalPreferences {
  try {
    const raw = window.localStorage.getItem(PREFS_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    const parsed = JSON.parse(raw) as Partial<LocalPreferences>;
    return {
      retentionHours:
        typeof parsed.retentionHours === 'number' && parsed.retentionHours >= 1
          ? Math.min(168, parsed.retentionHours)
          : DEFAULT_PREFERENCES.retentionHours,
      maxImageMb:
        typeof parsed.maxImageMb === 'number' && parsed.maxImageMb >= 1
          ? Math.min(25, parsed.maxImageMb)
          : DEFAULT_PREFERENCES.maxImageMb,
      maxVideoMb:
        typeof parsed.maxVideoMb === 'number' && parsed.maxVideoMb >= 1
          ? Math.min(500, parsed.maxVideoMb)
          : DEFAULT_PREFERENCES.maxVideoMb,
    };
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

export function savePreferences(prefs: LocalPreferences): void {
  try {
    window.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
  } catch {
    // Ignore storage errors
  }
}
