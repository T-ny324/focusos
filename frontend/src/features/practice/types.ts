/** Mirrors backend/modules/practice/schemas.py field-for-field (snake_case, as the API sends it). */

export type QuestionKind = 'probability' | 'brainteaser' | 'leetcode'
export type QuestionOutcome = 'solved' | 'failed' | 'hint'
export type ReviewResult = 'again' | 'hard' | 'good' | 'easy'

/** POST /questions body; also the PUT body (full replacement). Omitted fields take schema defaults. */
export interface QuestionCreate {
  kind: QuestionKind
  /** 1–120 chars, e.g. TradingInterview, Green book, LeetCode. */
  source: string
  /** Problem name/number, ≤ 200 chars. */
  title?: string | null
  /** Normalised server-side to lower-kebab (see topics.ts for the client mirror). */
  topics?: string[]
  /** 1–5, default 3. */
  difficulty?: number
  outcome: QuestionOutcome
  time_minutes?: number | null
  /** C++ / Python (LeetCode), ≤ 20 chars. */
  language?: string | null
  /** Key insight / what I missed, ≤ 2000 chars. */
  insight?: string | null
  url?: string | null
  /** ISO datetime; defaults to now. On PUT, omitting it keeps the original timestamp. */
  logged_at?: string | null
}

export interface QuestionOut {
  id: number
  kind: QuestionKind
  source: string
  title: string | null
  topics: string[]
  difficulty: number
  outcome: QuestionOutcome
  time_minutes: number | null
  language: string | null
  insight: string | null
  url: string | null
  /** ISO datetime, UTC. */
  logged_at: string
  /** YYYY-MM-DD with the 04:00 rollover. */
  day_key: string
  review_item_id: number | null
}

/** GET /quick-defaults?kind= — what the quick-log form pre-fills. */
export interface QuickDefaults {
  kind: QuestionKind
  source: string | null
  language: string | null
  recent_sources: string[]
  recent_topics: string[]
}

/** GET /today?day_key= */
export interface TodayPractice {
  day_key: string
  total: number
  /** Every kind is present (0 where empty). */
  by_kind: Record<QuestionKind, number>
  solved: number
  failed_or_hint: number
  due_reviews: number
}

/** GET /topics?start=&end= — one row per (topic, kind), weakest first. */
export interface TopicStat {
  topic: string
  kind: QuestionKind
  attempts: number
  solved: number
  /** solved / attempts, 0–1. */
  accuracy: number
  avg_minutes: number | null
  last_attempt_day: string | null
}

/** GET /trend?weeks= — one row per (ISO week, kind) that had attempts, oldest first. */
export interface AccuracyTrendPoint {
  /** ISO "YYYY-Www". */
  week_key: string
  kind: QuestionKind
  attempts: number
  accuracy: number
  avg_minutes: number | null
}

// --- spaced repetition (M2) ---------------------------

export interface ReviewItemOut {
  id: number
  question: QuestionOut
  ease: number
  interval_days: number
  due_day: string
  reps: number
  lapses: number
  last_result: ReviewResult | null
  last_reviewed_day: string | null
}

export interface ReviewRequest {
  result: ReviewResult
  time_minutes?: number | null
  note?: string | null
}

/** GET /reviews/summary */
export interface ReviewQueueSummary {
  due_today: number
  due_tomorrow: number
  total_items: number
  reviewed_today: number
}
