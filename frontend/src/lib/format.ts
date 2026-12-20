export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatPercent(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) return "—";
  return `${(ratio * 100).toFixed(1)}%`;
}

export function safeHttpUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.toString() : null;
  } catch {
    return null;
  }
}

export const CATEGORIES = [
  { value: "all", label: "All categories" },
  { value: "general", label: "General" },
  { value: "scholarship", label: "Scholarship" },
  { value: "procedure", label: "Procedure" },
  { value: "support", label: "Support" },
  { value: "resource", label: "Resources" },
  { value: "faq", label: "FAQs" },
] as const;

export const DOC_CATEGORIES = CATEGORIES.filter((c) => c.value !== "all");

export const LANGUAGES = [
  { value: "en", label: "English" },
  { value: "hi", label: "हिंदी (Hindi)" },
  { value: "mr", label: "मराठी (Marathi)" },
  { value: "hinglish", label: "Hinglish" },
] as const;

export const DOC_LANGUAGES = [
  { value: "en", label: "English (en)" },
  { value: "hi", label: "Hindi (hi)" },
  { value: "mr", label: "Marathi (mr)" },
] as const;

export const REASON_LABELS: Record<string, string> = {
  low_confidence: "Needs verification",
  user_request: "Student request",
  sensitive: "Sensitive escalation",
  model_flag: "Flagged for review",
};

export const STATUS_LABELS: Record<string, string> = {
  open: "Open",
  in_review: "In Review",
  resolved: "Resolved",
  active: "Active",
  draft: "Draft",
  archived: "Archived",
  failed: "Failed",
  queued: "Queued",
  processing: "Processing",
  ready: "Ready",
  saved: "Saved",
  applied: "Applied",
  dismissed: "Dismissed",
};

export interface UiStrings {
  heading: string;
  subtitle: string;
  placeholder: string;
  send: string;
  checking: string;
  talkToStaff: string;
  lowConfidenceNotice: string;
  helpful: string;
  notHelpful: string;
  examplesLabel: string;
  originalText: string;
}

export const UI_STRINGS: Record<string, UiStrings> = {
  en: {
    heading: "How can we help you today?",
    subtitle: "Ask about syllabi, examinations, grading, scholarships, or procedures. Every answer cites verified institutional documents.",
    placeholder: "Ask a question in English, Hindi, Marathi, or Hinglish…",
    send: "Ask",
    checking: "Searching verified documents…",
    talkToStaff: "Talk to Staff",
    lowConfidenceNotice: "Not fully certain. Please verify this with the college staff.",
    helpful: "Helpful",
    notHelpful: "Not helpful",
    examplesLabel: "Try a common question",
    originalText: "Original text",
  },
  hi: {
    heading: "आज हम आपकी क्या सहायता कर सकते हैं?",
    subtitle: "पाठ्यक्रम, परीक्षा, ग्रेडिंग, छात्रवृत्ति या प्रक्रियाओं के बारे में पूछें। प्रत्येक उत्तर सत्यापित दस्तावेज़ों से जुड़ा होता है।",
    placeholder: "हिंदी, अंग्रेजी, मराठी या Hinglish में प्रश्न पूछें…",
    send: "पूछें",
    checking: "सत्यापित दस्तावेज़ खोजे जा रहे हैं…",
    talkToStaff: "स्टाफ से बात करें",
    lowConfidenceNotice: "पूरी तरह निश्चित नहीं। कृपया कॉलेज स्टाफ से इसकी पुष्टि करें।",
    helpful: "उपयोगी",
    notHelpful: "उपयोगी नहीं",
    examplesLabel: "एक सामान्य प्रश्न आज़माएँ",
    originalText: "मूल पाठ",
  },
  mr: {
    heading: "आज आम्ही तुम्हाला कशी मदत करू शकतो?",
    subtitle: "अभ्यासक्रम, परीक्षा, ग्रेडिंग, शिष्यवृत्ती किंवा प्रक्रियांबद्दल विचारा. प्रत्येक उत्तर पडताळलेल्या दस्तऐवजांवर आधारित आहे.",
    placeholder: "मराठी, इंग्रजी, हिंदी किंवा Hinglish मध्ये प्रश्न विचारा…",
    send: "विचारा",
    checking: "पडताळलेले दस्तऐवज तपासत आहे…",
    talkToStaff: "कर्मचाऱ्यांशी बोला",
    lowConfidenceNotice: "पूर्णपणे खात्री नाही. कृपया कॉलेज कर्मचाऱ्यांकडून याची पडताळणी करा.",
    helpful: "उपयुक्त",
    notHelpful: "उपयुक्त नाही",
    examplesLabel: "एक सामान्य प्रश्न विचारा",
    originalText: "मूळ मजकूर",
  },
  hinglish: {
    heading: "Aaj hum aapki kya help kar sakte hain?",
    subtitle: "Syllabus, exams, grading, scholarships ya procedures ke baare mein poochiye. Har answer verified institutional documents par based hai.",
    placeholder: "English, Hindi, Marathi ya Hinglish mein question likhein…",
    send: "Ask",
    checking: "Verified documents check kar rahe hain…",
    talkToStaff: "Talk to Staff",
    lowConfidenceNotice: "Not fully certain. Please verify this with the college staff.",
    helpful: "Helpful",
    notHelpful: "Not helpful",
    examplesLabel: "Common questions try karein",
    originalText: "Original text",
  },
};

export const EXAMPLE_QUESTIONS = [
  "What are the subjects in Sem 4?",
  "What is the Course Objectives (CO) of Python Programming?",
  "What is the internal and external marks split?",
  "O grade ke liye kitna SGPI chahiye?",
];

const CATEGORY_SOURCE_LABELS: Record<string, string> = {
  scholarship: "Scholarship Guidelines",
  procedure: "Procedure Guide",
  support: "Student Support Guide",
  resource: "Learning Resource",
  faq: "Verified FAQ",
  general: "Official Document",
};

/**
 * Return a clean, student-friendly source title without exposing raw `.pdf` filenames,
 * numeric prefixes, or internal storage names.
 */
export function friendlySourceTitle(
  filename: string | null | undefined,
  category?: string,
): string {
  const lower = (filename ?? "").toLowerCase();
  if (lower === "staff_verified_faq" || category === "faq") {
    return "Verified FAQ";
  }
  if (
    lower.includes("information-technology") ||
    lower.includes("information technology") ||
    lower.includes("b.sc.-it") ||
    lower.includes("bsc-it")
  ) {
    return "IT Syllabi";
  }
  if (lower.includes("syllab")) {
    return "Course Syllabi";
  }
  return CATEGORY_SOURCE_LABELS[category ?? "general"] ?? "Official Document";
}

/**
 * Strip internal chunk heading prefixes like `[6.9 N B.Sc. ... | 7 Course Objectives (CO):]`
 * before displaying text to students.
 */
export function cleanStudentSnippet(raw: string): string {
  return raw
    .replace(/^\s*\[[^\]]*\|[^\]]*\]\s*/g, "")
    .replace(/^\s*\[[^\]]+\.pdf[^\]]*\]\s*/i, "")
    .trim();
}

/**
 * Rewrite technical backend fallback warnings into calm, student-friendly messages.
 */
export function friendlyWarning(raw: string): string {
  const lower = raw.toLowerCase();
  if (lower.includes("http 503") || lower.includes("high demand") || lower.includes("overloaded")) {
    return "Summary is temporarily unavailable due to high demand. Showing the verified document excerpt below.";
  }
  if (lower.includes("http 429") || lower.includes("quota") || lower.includes("rate limit")) {
    return "Summary is temporarily busy. Showing the verified document excerpt below.";
  }
  if (lower.includes("llm generation failed") || lower.includes("llm unavailable")) {
    return "Summary is temporarily unavailable. Showing the verified document excerpt below.";
  }
  if (lower.includes("grounding verification")) {
    return "Showing the verified document excerpt directly so you can review exact details.";
  }
  return raw;
}
