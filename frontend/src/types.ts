export interface EditEvent {
  title: string
  wiki: string
  user: string
  comment?: string
  timestamp?: number
  type?: string
  bot?: boolean
  length?: { old?: number; new?: number }
  minor?: boolean
  [key: string]: unknown
}

export interface Stats {
  edits_per_minute: number
  top_pages: [string, number][]
  wiki_counts: WikiCounts
  total: number
}

export interface WikiCounts {
  [wiki: string]: number
}
