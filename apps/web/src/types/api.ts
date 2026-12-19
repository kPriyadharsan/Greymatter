/**
 * TypeScript definitions mirroring FastAPI Pydantic DTOs in
 * `apps/api/src/psychobos/api/schemas.py`.
 */

export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface ApiErrorEnvelope {
  error: ApiErrorBody;
}

export interface QdrantHealth {
  mode: string;
  collection: string;
  ready: boolean;
  points_count: number | null;
  detail: string | null;
}

export interface ModelsHealth {
  chat: string;
  embedding: string;
  embedding_dim: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  qdrant: QdrantHealth;
  models: ModelsHealth;
}

export interface DocumentSummary {
  doc_id: string;
  filename: string;
  file_type: string;
  content_hash: string;
  source: string;
  chunk_count: number;
  page_count: number | null;
  tags: string[];
  ingested_at: string;
}

export interface DocumentUploadResponse {
  doc_id: string;
  filename: string;
  file_type: string;
  content_hash: string;
  chunk_count: number;
  page_count: number | null;
  tags: string[];
  status: "indexed" | "skipped";
  ingested_at: string;
}

export interface DocumentListResponse {
  items: DocumentSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface DeleteDocumentResponse {
  doc_id: string;
  deleted_chunks: number;
}

export interface QueryFilters {
  doc_ids?: string[];
  tags?: string[];
}

export interface QueryRequest {
  question: string;
  top_k?: number;
  score_threshold?: number;
  filters?: QueryFilters;
  include_snippets?: boolean;
}

export type CitationStatus = "cited" | "uncited" | "no_sources" | "invalid_citations";

export interface SourceCitation {
  index: number;
  source_id?: string;
  doc_id: string;
  filename: string;
  page: number | null;
  chunk_index: number;
  score: number;
  snippet: string | null;
  cited?: boolean;
}

export interface TokenUsage {
  input_tokens: number | null;
  output_tokens: number | null;
}

export interface QueryResponse {
  answer: string;
  sources: SourceCitation[];
  cited_indices: number[];
  invalid_citation_indices: number[];
  citation_status: CitationStatus;
  citation_warning: string | null;
  model: string;
  usage: TokenUsage;
  latency_ms: number;
}

export interface StreamDonePayload {
  model: string;
  usage: TokenUsage;
  latency_ms: number;
  cited_indices?: number[];
  invalid_citation_indices?: number[];
  citation_status?: CitationStatus;
  citation_warning?: string | null;
}

export interface StreamErrorPayload {
  code: string;
  message: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceCitation[];
  citedIndices?: number[];
  invalidCitationIndices?: number[];
  citationStatus?: CitationStatus;
  citationWarning?: string | null;
  model?: string;
  usage?: TokenUsage;
  latencyMs?: number;
  error?: string;
  isStreaming?: boolean;
  createdAt: string;
}
