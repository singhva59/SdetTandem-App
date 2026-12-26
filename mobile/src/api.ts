export type ApiKeyField =
  | "SARVAM_API_KEY"
  | "GROQ_API_KEY"
  | "GEMINI_API_KEY"
  | "CLOUDFLARE_API_TOKEN"
  | "CLOUDFLARE_ACCOUNT_ID"
  | "TAVILY_API_KEY";

export type ApiKeyStatus = {
  configured: boolean;
  masked: string;
  used_today: number;
  daily_limit: number;
  remaining_today: number;
  unit: string;
  plan_tier: string;
  live_status: string;
  last_checked_at: string;
};

export type User = {
  id: number;
  email: string;
  name: string;
  created_at: string;
};

export type Channel = {
  id: number;
  channel_slug: string;
  title: string;
  handle: string;
  niche: string;
  language_mode: "hinglish" | "english";
  narration_mode: "solo" | "dialogue";
  schedule_time_ist: string;
  auto_publish_enabled: boolean;
  youtube_connected: boolean;
};

export type Job = {
  id: number;
  channel_id: number;
  topic: string;
  privacy_mode: "dry_run" | "unlisted" | "scheduled" | "public";
  mock_ai: boolean;
  status: "queued" | "running" | "completed" | "failed";
  current_stage: string;
  progress_pct: number;
  project_id: string;
  youtube_title: string;
  youtube_url: string;
  error_message: string;
  logs: string[];
  created_at: string;
};

export class ApiClient {
  baseUrl: string;
  token: string | null;

  constructor(baseUrl: string, token: string | null = null) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    this.token = token;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...((init.headers as Record<string, string>) || {}),
    };
    if (this.token) {
      headers.Authorization = `Bearer ${this.token}`;
    }
    const resp = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    const text = await resp.text();
    let data: any = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { detail: text };
    }
    if (!resp.ok) {
      throw new Error(data.detail || `Request failed (${resp.status})`);
    }
    return data as T;
  }

  me() {
    return this.request<{ authenticated: boolean; user: User | null }>("/api/me");
  }

  register(email: string, password: string, name: string) {
    return this.request<{ access_token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, name }),
    });
  }

  login(email: string, password: string) {
    return this.request<{ access_token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
  }

  deleteAccount() {
    return this.request<{ status: string }>("/api/auth/me", { method: "DELETE" });
  }

  listChannels() {
    return this.request<{ channels: Channel[] }>("/api/channels");
  }

  createChannel(payload: {
    title: string;
    handle: string;
    niche: string;
    language_mode: "hinglish" | "english";
    schedule_time_ist: string;
  }) {
    return this.request<{ channel: Channel }>("/api/channels", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  toggleAutoPublish(channelId: number, enabled: boolean) {
    return this.request<{ channel: Channel }>(`/api/channels/${channelId}`, {
      method: "PATCH",
      body: JSON.stringify({ auto_publish_enabled: enabled }),
    });
  }

  getYouTubeAuthUrl(channelId: number) {
    return this.request<{ auth_url: string }>(`/api/channels/${channelId}/youtube-auth-url`);
  }

  listJobs() {
    return this.request<{ jobs: Job[] }>("/api/jobs");
  }

  createJob(payload: {
    channel_id: number;
    topic: string;
    privacy_mode: "dry_run" | "unlisted" | "scheduled" | "public";
    mock_ai: boolean;
  }) {
    return this.request<{ job: Job }>("/api/jobs", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  videoUrl(jobId: number): string {
    return `${this.baseUrl}/api/jobs/${jobId}/video?token=${encodeURIComponent(this.token || "")}`;
  }

  getApiKeys() {
    return this.request<{ keys: Record<ApiKeyField, ApiKeyStatus> }>("/api/keys");
  }

  updateApiKeys(payload: Partial<Record<ApiKeyField, string>>) {
    return this.request<{ keys: Record<ApiKeyField, ApiKeyStatus> }>("/api/keys", {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  checkApiKeys() {
    return this.request<{ keys: Record<ApiKeyField, ApiKeyStatus> }>("/api/keys/check", {
      method: "POST",
    });
  }
}
