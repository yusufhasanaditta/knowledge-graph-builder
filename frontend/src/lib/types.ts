// Mirrors backend/app/schemas.py - keep in sync.
export type NodeType = "concept" | "decision" | "system" | "question" | "claim";
export type Relation =
  | "depends_on" | "blocks" | "part_of" | "contradicts" | "relates_to" | "decides" | "answers" | "implements";
export type Severity = "low" | "medium" | "high";

export interface KGNode {
  id: string;
  label: string;
  type: NodeType;
  source: "audio" | "screen" | "manual" | "replay";
  timestamp_sec: number;
  timestamp_label: string;
  summary: string;
  confidence: number;
  speakers: string[];
  aliases: string[];
  frame_id: string | null;
  mentions: number;
  updated_at_sec: number;
  has_conflict: boolean;
}

export interface KGEdge {
  id: string;
  source: string;
  target: string;
  relation: Relation;
  weight: number;
  timestamp_sec: number;
}

export interface ActionItem {
  id: string;
  task: string;
  owner: string;
  deadline: string | null;
  status: "open" | "completed" | "dismissed";
  source_timestamp: string;
  timestamp_sec: number;
  node_id: string | null;
}

export interface Contradiction {
  id: string;
  severity: Severity;
  current_claim: string;
  prior_meeting: string;
  prior_session_id: string | null;
  prior_claim: string;
  conflicting_node_id: string | null;
  rationale: string;
  status: "unresolved" | "resolved" | "dismissed";
  timestamp_sec: number;
}

export interface TranscriptLine {
  id: string;
  speaker: string;
  text: string;
  timestamp_sec: number;
  source: "audio" | "ocr";
  redactions: number;
}

export interface Frame {
  id: string;
  timestamp_sec: number;
  diff_ratio: number;
  ocr_text: string;
  caption: string;
}

export interface SessionMeta {
  id: string;
  title: string;
  kind: "meeting" | "lecture";
  workspace_id: string;
  created_by: string;
  created_at: number;
  status: "live" | "ended";
  duration_sec: number;
  consent_by: string | null;
  consent_at: number | null;
  speaker_names: Record<string, string>;
  is_historical: boolean;
  is_demo: boolean;
  summary: string;
}

export interface SessionSnapshot {
  meta: SessionMeta;
  nodes: KGNode[];
  edges: KGEdge[];
  action_items: ActionItem[];
  contradictions: Contradiction[];
  transcript: TranscriptLine[];
  frames: Frame[];
}

export interface GraphDiff {
  session_id: string;
  timestamp_sec: number;
  added_nodes: KGNode[];
  updated_nodes: KGNode[];
  added_edges: KGEdge[];
  action_items: ActionItem[];
  contradictions: Contradiction[];
}

export type ServerMessage =
  | { type: "snapshot"; snapshot: SessionSnapshot }
  | { type: "graph_diff"; diff: GraphDiff }
  | { type: "transcript"; line: TranscriptLine }
  | { type: "frame"; frame: Frame }
  | { type: "action_update"; item: ActionItem }
  | { type: "contradiction_update"; item: Contradiction }
  | { type: "session"; meta: SessionMeta }
  | { type: "status"; extractor: string }
  | { type: "replay"; state: "started" | "done" | "stopped"; ai?: boolean }
  | { type: "clock"; t: number }
  | { type: "pong"; client_ts?: number }
  | { type: "error"; message: string };

export interface Me {
  username: string;
  role: "viewer" | "editor" | "admin" | "redaction_reviewer";
  workspace_id: string;
  display_name: string;
  permissions: string[];
}

export interface AppConfig {
  llm_provider: string;
  llm_available: boolean;
  server_stt: boolean;
  embedder: string;
  retention_days: number;
}

export interface Citation {
  n: number;
  session_id: string;
  session_title: string;
  timestamp_label: string;
  timestamp_sec: number;
  speaker: string | null;
  text: string;
  node_id: string | null;
}

export interface AskResult {
  answer: string;
  citations: Citation[];
  mode: string;
}

export interface GlobalOccurrence {
  session_id: string;
  session_title: string;
  created_at: number;
  timestamp_label: string;
  summary: string;
  node_id: string;
}

export interface GlobalNode {
  id: string;
  label: string;
  type: NodeType;
  occurrences: GlobalOccurrence[];
  has_conflict: boolean;
  mentions: number;
  session_count: number;
}

export interface GlobalGraph {
  nodes: GlobalNode[];
  edges: { id: string; source: string; target: string; relation: Relation; weight: number; sessions: string[] }[];
  sessions: { id: string; title: string; created_at: number; is_historical: boolean }[];
}
