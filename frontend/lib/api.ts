const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

export type DentalResult = {
  condition_probable: string;
  icdas_stage_estimate: string;
  urgency: "routine" | "soon" | "urgent_24h" | "emergency";
  confidence: number;
  recommended_action: string;
  differential: string[];
  disclaimer: string;
  explanation?: string | null;
  pipeline_stages?: string[] | null;
  response_language: "fa" | "en" | "ar";
};

export type CaseResponse = {
  case_id: string;
  status: string;
  result: DentalResult | null;
  created_at?: string | null;
  input_preview?: string | null;
};

export type StructuredIntake = {
  pain_region?: string | null;
  tooth_hint?: string | null;
  severity?: number | null;
  duration_days?: number | null;
  swelling?: boolean | null;
  fever?: boolean | null;
  bleeding?: boolean | null;
  trauma?: boolean | null;
  triggers?: string[];
};

export type CaseListItem = {
  case_id: string;
  status: string;
  created_at: string;
  urgency?: "routine" | "soon" | "urgent_24h" | "emergency" | null;
  condition_probable?: string | null;
  input_preview?: string | null;
};


export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

function authHeaders(): Record<string, string> {
  const token = typeof window !== "undefined" ? localStorage.getItem("access_token") : null;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function clearAuth() {
  if (typeof window !== "undefined") {
    localStorage.removeItem("access_token");
  }
}

export async function login(email: string, password: string): Promise<string> {
  const body = new URLSearchParams({ username: email, password });
  const res = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!res.ok) {
    let detail = "login_failed";
    try {
      const data = await res.json();
      detail = data?.detail || detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  const data = await res.json();
  return data.access_token as string;
}

export async function register(
  email: string,
  password: string,
  fullName: string,
  preferredLanguage: string
): Promise<string> {
  const res = await fetch(`${API_URL}/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      email,
      password,
      full_name: fullName,
      preferred_language: preferredLanguage,
    }),
  });
  if (!res.ok) {
    let detail = "register_failed";
    try {
      const data = await res.json();
      detail = data?.detail || detail;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  const data = await res.json();
  return data.access_token as string;
}

export async function createDentalCase(
  textDescription: string,
  language: string,
  opts?: { structured?: StructuredIntake; photo_data_url?: string | null; photos_data_url?: string[] }
): Promise<CaseResponse> {
  const res = await fetch(`${API_URL}/dental/cases`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({
      text_description: textDescription,
      language,
      structured: opts?.structured,
      photo_data_url: opts?.photo_data_url,
      photos_data_url: opts?.photos_data_url,
    }),
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body?.detail || detail;
      if (detail && typeof detail === "object") {
        try { detail = JSON.stringify(detail); } catch { detail = "request_failed"; }
      }
    } catch {
      // response wasn't JSON — keep the generic HTTP status detail
    }
    // Stale / missing token → force re-login on the client
    if (res.status === 401) {
      clearAuth();
    }
    throw new ApiError(res.status, detail);
  }
  return res.json();
}


export async function listDentalCases(): Promise<CaseListItem[]> {
  const res = await fetch(`${API_URL}/dental/cases`, {
    method: "GET",
    headers: { ...authHeaders() },
  });
  if (!res.ok) {
    let detail = "create_failed";
    try {
      const data = await res.json();
      detail = data?.detail || detail;
    if (detail && typeof detail === "object") {
      detail = (detail as any).msg || JSON.stringify(detail);
    }
    } catch {
      /* ignore */
    }
    if (res.status === 401) {
      clearAuth();
    }
    throw new ApiError(res.status, detail);
  }
  const data = await res.json();
  return (data.items || []) as CaseListItem[];
}



export async function transcribeAudio(
  blob: Blob,
  language: string,
  filename = "recording.webm"
): Promise<string> {
  const form = new FormData();
  form.append("file", blob, filename);
  form.append("language", language);
  const res = await fetch(`${API_URL}/stt/transcribe`, {
    method: "POST",
    headers: { ...authHeaders() },
    body: form,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body?.detail || detail;
    } catch {
      /* ignore */
    }
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, detail);
  }
  const data = await res.json();
  return (data.transcript || "") as string;
}


export type Clinic = {
  id: string;
  name_en: string;
  name_ar?: string;
  name_fa?: string;
  area: string;
  city: string;
  phone: string;
  whatsapp?: string;
  address_en?: string;
  address_fa?: string;
  hours_en?: string;
  accepts_urgent?: boolean;
  notes_en?: string;
  maps_url?: string;
  maps_query?: string;
};

export async function fetchClinics(): Promise<Clinic[]> {
  const res = await fetch(`${API_URL}/clinics`);
  if (!res.ok) throw new ApiError(res.status, "clinics_failed");
  const data = await res.json();
  return data.clinics || [];
}

export async function getConsentStatus(): Promise<{ granted: boolean; granted_at?: string | null }> {
  const res = await fetch(`${API_URL}/consent/status`, { headers: { ...authHeaders() } });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "consent_status_failed");
  }
  return res.json();
}

export async function grantConsent(): Promise<void> {
  const res = await fetch(`${API_URL}/consent`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ consent_type: "ai_analysis_v1", granted: true }),
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "consent_failed");
  }
}

export async function createReferral(payload: {
  clinic_id: string;
  case_id?: string | null;
  patient_note?: string;
  preferred_contact?: string;
}): Promise<void> {
  const res = await fetch(`${API_URL}/referrals`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    let detail = "referral_failed";
    try {
      const b = await res.json();
      detail = b?.detail || detail;
    } catch { /* */ }
    throw new ApiError(res.status, detail);
  }
}

export type AdminStats = {
  users: number;
  cases: number;
  completed_cases: number;
  by_urgency: Record<string, number>;
  referrals_logged: number;
};

export async function fetchAdminStats(): Promise<AdminStats> {
  const res = await fetch(`${API_URL}/admin/stats`, { headers: { ...authHeaders() } });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, res.status === 403 ? "admin_forbidden" : "admin_stats_failed");
  }
  return res.json();
}

export async function fetchAdminReferrals(): Promise<any[]> {
  const res = await fetch(`${API_URL}/admin/referrals`, { headers: { ...authHeaders() } });
  if (!res.ok) throw new ApiError(res.status, "admin_referrals_failed");
  const data = await res.json();
  return data.referrals || [];
}


export async function submitFollowUp(
  caseId: string,
  status: "better" | "same" | "worse",
  note?: string
): Promise<void> {
  const res = await fetch(`${API_URL}/dental/cases/${caseId}/follow-up`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ status, note }),
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "follow_up_failed");
  }
}

export async function createShareLink(
  caseId: string,
  photos?: string[]
): Promise<{ token: string; url_path: string; expires_at: string }> {
  const body =
    photos && photos.length
      ? JSON.stringify({ photos: photos.slice(0, 4) })
      : JSON.stringify({});
  const res = await fetch(`${API_URL}/dental/cases/${encodeURIComponent(caseId)}/share`, {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body,
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "share_failed");
  }
  return res.json();
}

export async function fetchSharedCase(token: string): Promise<{
  case_id: string;
  created_at?: string | null;
  result: DentalResult | null;
  input_preview?: string | null;
  disclaimer: string;
  explanation?: string | null;
  pipeline_stages?: string[] | null;
  photos?: string[] | null;
}> {
  const res = await fetch(`${API_URL}/dental/share/${encodeURIComponent(token)}`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = "share_not_found";
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch { /* */ }
    throw new ApiError(res.status, detail);
  }
  return res.json();
}


export type PatientProfile = {
  birth_year?: number | null;
  gender?: string | null;
  country?: string | null;
  diabetes?: boolean;
  pregnancy?: boolean;
  smoker?: boolean;
  allergies_note?: string | null;
  meds_note?: string | null;
  history_flags?: Record<string, boolean> | null;
};

export async function fetchProfile(): Promise<PatientProfile> {
  const res = await fetch(`${API_URL}/profile`, { headers: { ...authHeaders() } });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "profile_failed");
  }
  return res.json();
}

/** Alias used by AccountSidebar / app page */
export async function getProfile(): Promise<PatientProfile> {
  return fetchProfile();
}


export async function updateProfile(payload: PatientProfile): Promise<PatientProfile> {
  const res = await fetch(`${API_URL}/profile`, {
    method: "PUT",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "profile_update_failed");
  }
  return res.json();
}


export async function getDentalCase(caseId: string): Promise<CaseResponse> {
  const res = await fetch(`${API_URL}/dental/cases/${encodeURIComponent(caseId)}`, {
    method: "GET",
    headers: { ...authHeaders(), Accept: "application/json" },
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    let detail: string = "case_fetch_failed";
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail)) detail = JSON.stringify(body.detail);
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json();
}

export async function deleteDentalCase(caseId: string): Promise<void> {
  const res = await fetch(`${API_URL}/dental/cases/${caseId}`, {
    method: "DELETE",
    headers: { ...authHeaders() },
  });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "delete_failed");
  }
}


export type LiteraturePaper = {
  title: string;
  year?: string | null;
  journal?: string | null;
  doi?: string | null;
  source_url?: string | null;
  abstract_snippet?: string | null;
};

export type LiteratureSearchResponse = {
  query: string;
  keywords: string[];
  papers: LiteraturePaper[];
  treatment_hint: string;
};

export async function searchLiterature(
  q: string,
  lang: string = "en"
): Promise<LiteratureSearchResponse> {
  const url = `${API_URL}/literature/search?q=${encodeURIComponent(q)}&lang=${encodeURIComponent(lang)}`;
  const res = await fetch(url, { headers: { ...authHeaders() } });
  if (!res.ok) {
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, "literature_failed");
  }
  return res.json();
}


export type ChatAssistantResponse = {
  reply: string;
  suggestions: string[];
};

export async function chatAssistant(
  message: string,
  language: string,
  history: { role: string; content: string }[] = []
): Promise<ChatAssistantResponse> {
  const res = await fetch(`${API_URL}/chat/assistant`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({ message, language, history }),
  });
  if (!res.ok) {
    let detail = "chat_failed";
    try {
      const body = await res.json();
      detail = body?.detail || detail;
      if (detail && typeof detail === "object") {
        try {
          detail = JSON.stringify(detail);
        } catch {
          detail = "chat_failed";
        }
      }
    } catch {
      /* ignore */
    }
    if (res.status === 401) clearAuth();
    throw new ApiError(res.status, String(detail));
  }
  return res.json();
}
