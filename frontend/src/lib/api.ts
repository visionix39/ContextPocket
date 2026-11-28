export type Document = {
  id: number;
  title: string;
  filename: string;
  file_type: "pdf" | "md" | "txt";
  subject: string;
  color: string;
  status: "processing" | "ready" | "failed";
  error: string | null;
  page_count: number;
  char_count: number;
  chunk_count: number;
  created_at: string;
};

export type Chunk = {
  id: number;
  document_id: number;
  index: number;
  text: string;
  page: number | null;
  heading: string | null;
};

export type SearchHit = {
  chunk_id: number;
  document_id: number;
  document_title: string;
  subject: string;
  color: string;
  page: number | null;
  heading: string | null;
  text: string;
  score: number;
};

export type AskResponse = {
  query: string;
  answer: string;
  mode: "llm" | "extractive";
  model: string | null;
  sources: SearchHit[];
};

export type SubjectSummary = {
  subject: string;
  color: string;
  document_count: number;
  chunk_count: number;
};

export type Health = {
  status: string;
  embedding_backend: string;
  embedding_model: string;
  embedding_dim: number | null;
  database: "sqlite" | "postgresql" | string;
  llm_available: boolean;
  llm_model: string;
  llm_provider: string; // "ollama" or the API host
  documents: number;
  chunks: number;
  index_size: number;
  question_sets: number;
  questions: number;
  attempts: number;
  due_today: number;
  weak_concepts: number;
};

export type QuestionKind = "mcq" | "short" | "flashcard";

export type SourceRef = {
  document_id: number;
  document_title: string;
  subject: string;
  color: string;
  page: number | null;
  heading: string | null;
};

export type Question = {
  id: number;
  set_id: number;
  chunk_id: number;
  kind: QuestionKind;
  prompt: string;
  options: string[];
  answer: string;
  explanation: string | null;
  concept: string;
  difficulty: number;
  evidence: string;
  generator: "llm" | "rules";
  support: "supported" | "weak" | "unsupported" | null;
  support_score: number | null;
  source: SourceRef;
};

export type QuestionSetSummary = {
  id: number;
  title: string;
  subject: string | null;
  document_id: number | null;
  topic: string | null;
  kinds: QuestionKind[];
  generator: "llm" | "rules" | "mixed";
  model: string | null;
  created_at: string;
  question_count: number;
  counts: Partial<Record<QuestionKind, number>>;
  color: string;
};

export type QuestionSet = QuestionSetSummary & { questions: Question[] };

export type GenerateRequest = {
  kinds: QuestionKind[];
  count: number;
  subject?: string;
  document_ids?: number[];
  topic?: string;
  title?: string;
};

export type GradeResponse = {
  question_id: number;
  verdict: "correct" | "partial" | "missed";
  score: number;
  similarity: number;
  coverage: number;
  missing_terms: string[];
  reference: string;
  explanation: string | null;
};

// --- Milestone 3: adaptive revision ---------------------------------------

export type Verdict = "correct" | "partial" | "missed";
export type ConceptStatus = "new" | "weak" | "shaky" | "solid" | "mastered";
/** 1 guessing · 2 fairly sure · 3 certain */
export type Confidence = 1 | 2 | 3;

export type AttemptRequest = {
  question_id: number;
  answer?: string;
  verdict?: Verdict; // flashcards are self-rated
  confidence?: Confidence;
  time_ms?: number;
};

export type ConceptState = {
  id: number;
  subject: string;
  concept: string;
  status: ConceptStatus;
  reason: string;
  mastery: number;
  attempts: number;
  correct: number;
  partial: number;
  missed: number;
  streak: number;
  lapses: number;
  overconfident: number;
  ease: number;
  interval_days: number;
  repetitions: number;
  due_at: string | null;
  last_reviewed_at: string | null;
  recent: Verdict[];
  question_count: number;
  color: string;
};

export type Schedule = {
  quality: number;
  interval_days: number;
  due_at: string | null;
  ease: number;
  explanation: string;
};

export type AttemptOut = {
  attempt_id: number;
  question_id: number;
  kind: QuestionKind;
  verdict: Verdict;
  score: number;
  confidence: Confidence | null;
  similarity: number | null;
  coverage: number | null;
  missing_terms: string[];
  reference: string;
  explanation: string | null;
  concept: ConceptState;
  previous_status: ConceptStatus;
  schedule: Schedule;
};

export type QueueBucket = "weak" | "due" | "new" | "ahead";

export type QueueItem = {
  question: Question;
  bucket: QueueBucket;
  reason: string;
  concept: ConceptState | null;
};

export type Queue = {
  subject: string | null;
  items: QueueItem[];
  weak: number;
  due: number;
  new: number;
  ahead: number;
  total_concepts: number;
  next_due_at: string | null;
};

export type ReviewStats = {
  subject: string | null;
  today_attempts: number;
  today_correct: number;
  streak_days: number;
  accuracy_7d: number | null;
  by_status: Record<ConceptStatus, number>;
  days: { date: string; attempts: number; correct: number }[];
  due: number;
  weak: number;
  new: number;
  total_concepts: number;
};

// --- Milestone 4: concept graph & evaluation --------------------------------

export type GraphNode = {
  id: string;
  concept: string;
  subject: string;
  color: string;
  question_count: number;
  kinds: Partial<Record<QuestionKind, number>>;
  document_ids: number[];
  documents: { id: number; title: string }[];
  evidence: string;
  status: ConceptStatus;
  mastery: number;
  reason: string;
  attempts: number;
  due_at: string | null;
  degree: number;
};

export type GraphEdge = { source: string; target: string; weight: number; kinds: ("passage" | "mention" | "similar")[] };
export type Graph = { subject: string | null; nodes: GraphNode[]; edges: GraphEdge[] };

export type FlaggedQuestion = {
  id: number;
  set_id: number;
  set_title: string;
  kind: QuestionKind;
  prompt: string;
  answer: string;
  evidence: string;
  concept: string;
  generator: string;
  support: "weak" | "unsupported";
  support_score: number;
  document_title: string;
};

export type SupportSummary = {
  total: number;
  supported: number;
  weak: number;
  unsupported: number;
  unchecked: number;
  rechecked: number;
  flagged: FlaggedQuestion[];
};

export type RetrievalItem = {
  id: string;
  question: string;
  expect_phrase: string;
  rank: number | null;
  relevant: boolean;
  top: { document_title: string; heading: string | null; page: number | null; score: number }[];
};

export type RetrievalEval = {
  eval_set: string;
  n: number;
  k: number;
  hit_at_1: number | null;
  hit_at_3: number | null;
  hit_at_k: number | null;
  mrr: number | null;
  items: RetrievalItem[];
};

const BASE = "/api";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const fetcher = <T,>(path: string) => fetch(`${BASE}${path}`).then((r) => handle<T>(r));

const postJson = <T,>(path: string, body: unknown, method = "POST") =>
  fetch(`${BASE}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).then((r) => handle<T>(r));

export const api = {
  health: () => fetcher<Health>("/health"),
  documents: (subject?: string) =>
    fetcher<Document[]>(`/documents${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`),
  document: (id: number) => fetcher<Document>(`/documents/${id}`),
  chunks: (id: number) => fetcher<Chunk[]>(`/documents/${id}/chunks`),
  subjects: () => fetcher<SubjectSummary[]>("/documents/subjects"),
  upload: (file: File, subject?: string, title?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (subject) form.append("subject", subject);
    if (title) form.append("title", title);
    return fetch(`${BASE}/documents`, { method: "POST", body: form }).then((r) => handle<Document>(r));
  },
  deleteDocument: (id: number) => fetch(`${BASE}/documents/${id}`, { method: "DELETE" }).then((r) => handle<void>(r)),
  updateDocument: (id: number, body: Partial<Pick<Document, "title" | "subject" | "color">>) =>
    fetch(`${BASE}/documents/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => handle<Document>(r)),
  search: (query: string, opts: { k?: number; subject?: string; document_ids?: number[] } = {}) =>
    fetch(`${BASE}/search`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, ...opts }),
    }).then((r) => handle<{ query: string; hits: SearchHit[] }>(r)),
  ask: (query: string, opts: { k?: number; subject?: string; document_ids?: number[] } = {}) =>
    fetch(`${BASE}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, ...opts }),
    }).then((r) => handle<AskResponse>(r)),
  studySets: (subject?: string) =>
    fetcher<QuestionSetSummary[]>(`/study/sets${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`),
  studySet: (id: number) => fetcher<QuestionSet>(`/study/sets/${id}`),
  generateSet: (body: GenerateRequest) => postJson<QuestionSet>("/study/sets", body),
  deleteSet: (id: number) => fetch(`${BASE}/study/sets/${id}`, { method: "DELETE" }).then((r) => handle<void>(r)),
  grade: (question_id: number, answer: string) => postJson<GradeResponse>("/study/grade", { question_id, answer }),
  recordAttempt: (body: AttemptRequest) => postJson<AttemptOut>("/review/attempts", body),
  reviewQueue: (subject?: string, limit = 12) =>
    fetcher<Queue>(`/review/queue?limit=${limit}${subject ? `&subject=${encodeURIComponent(subject)}` : ""}`),
  reviewConcepts: (subject?: string) =>
    fetcher<ConceptState[]>(`/review/concepts${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`),
  reviewStats: (subject?: string) =>
    fetcher<ReviewStats>(`/review/stats${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`),
  graph: (subject?: string) => fetcher<Graph>(`/graph${subject ? `?subject=${encodeURIComponent(subject)}` : ""}`),
  supportSummary: () => fetcher<SupportSummary>("/eval/support"),
  recheckSupport: () => postJson<SupportSummary>("/eval/support", {}),
  runRetrievalEval: (k = 5) => postJson<RetrievalEval>("/eval/retrieval", { k }),
};

/** "today", "tomorrow", "in 3 days", "2 days overdue" — relative to now, in whole days. */
export function formatDue(iso: string | null): string {
  if (!iso) return "not scheduled";
  const ms = new Date(iso).getTime() - Date.now();
  const days = Math.ceil(ms / 86_400_000);
  if (ms <= 0 && days <= 0) {
    const over = Math.floor(-ms / 86_400_000);
    return over < 1 ? "today" : `${over} day${over === 1 ? "" : "s"} overdue`;
  }
  if (days <= 0) return "today";
  if (days === 1) return "tomorrow";
  return `in ${days} days`;
}
