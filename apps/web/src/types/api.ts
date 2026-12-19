/**
 * TypeScript definitions mirroring FastAPI Pydantic DTOs in
 * `apps/api/src/psychobos/api/schemas.py`.
 */

export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown>;
  retryable?: boolean;
  retry_after_seconds?: number;
}

export interface ApiErrorEnvelope {
  error: ApiErrorBody;
}

export interface VectorDbHealth {
  provider: string;
  collection: string;
  ready: boolean;
  vector_dim: number | null;
  points_count: number | null;
  detail: string | null;
}

export interface DatabaseHealth {
  provider: string;
  ready: boolean;
  migrations_ready: boolean;
  server_version: string | null;
  detail: string | null;
}

export interface ModelsHealth {
  chat: string;
  embedding: string;
  embedding_dim: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  gemini_configured: boolean;
  vector_db: VectorDbHealth;
  database: DatabaseHealth;
  models: ModelsHealth;
}

export type DocumentCategory =
  | "Book"
  | "Research Paper"
  | "Notes"
  | "Documentation"
  | "Other";

export const DOCUMENT_CATEGORIES: readonly DocumentCategory[] = [
  "Book",
  "Research Paper",
  "Notes",
  "Documentation",
  "Other",
] as const;

export type LibrarySort = "recent_updated" | "recent_added" | "title";

export interface DocumentSummary {
  doc_id: string;
  title: string;
  author: string | null;
  subtitle: string | null;
  category: DocumentCategory | string;
  publication_year: number | null;
  description: string | null;
  filename: string;
  file_type: string;
  content_hash: string;
  source: string;
  chunk_count: number;
  page_count: number | null;
  tags: string[];
  ingested_at: string;
  created_at?: string | null;
  updated_at?: string | null;
  status?: string;
  file_size_bytes?: number | null;
  active_version_id?: string | null;
  active_version_number?: number | null;
  version_count?: number;
  last_error?: string | null;
}

export interface DocumentUploadResponse {
  doc_id: string;
  version_id?: string | null;
  version_number?: number | null;
  title?: string;
  author?: string | null;
  category?: string;
  filename: string;
  file_type: string;
  content_hash: string;
  chunk_count: number;
  page_count: number | null;
  tags: string[];
  status: "indexed" | "skipped";
  ingested_at: string;
}

export interface DocumentMetadataUpdate {
  title?: string;
  author?: string | null;
  subtitle?: string | null;
  category?: DocumentCategory;
  publication_year?: number | null;
  description?: string | null;
  tags?: string[];
}

export interface DocumentVersionSummary {
  id: string;
  doc_id: string;
  version_number: number;
  filename: string;
  content_hash: string;
  file_size_bytes: number;
  page_count: number | null;
  chunk_count: number;
  embedding_model: string | null;
  chunking_config: Record<string, unknown>;
  text_bytes: number;
  embedding_bytes: number;
  status: string;
  is_active: boolean;
  created_at: string;
  completed_at: string | null;
  last_error: string | null;
}

export interface DocumentVersionListResponse {
  doc_id: string;
  items: DocumentVersionSummary[];
}

export interface StorageSummary {
  documents_count: number;
  active_versions_count: number;
  previous_versions_count: number;
  failed_versions_count: number;
  active_chunks_count: number;
  estimated_text_bytes: number;
  estimated_embedding_bytes: number;
  estimated_total_bytes: number;
  embedding_dim: number;
  bytes_per_float: number;
  is_estimate: boolean;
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
  conversation_id?: string;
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
  version_id?: string | null;
  title?: string | null;
  author?: string | null;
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
  conversation_id?: string | null;
  model: string;
  usage: TokenUsage;
  latency_ms: number;
}

export interface StreamDonePayload {
  model: string;
  usage: TokenUsage;
  latency_ms: number;
  conversation_id?: string;
  cited_indices?: number[];
  invalid_citation_indices?: number[];
  citation_status?: CitationStatus;
  citation_warning?: string | null;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationListResponse {
  items: ConversationSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface PersistedMessage {
  id: string;
  conversation_id: string;
  sequence: number;
  role: "user" | "assistant";
  content: string;
  status: "complete" | "interrupted" | "failed";
  citations: SourceCitation[];
  model: string | null;
  citation_status: CitationStatus | null;
  citation_warning: string | null;
  latency_ms: number | null;
  created_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: PersistedMessage[];
}

export interface DeleteConversationResponse {
  id: string;
  deleted: boolean;
}

export interface AuthUser {
  id: string;
  email: string;
  email_verified: boolean;
  display_name: string;
  picture_url: string | null;
}

export interface AuthMeResponse {
  authenticated: boolean;
  oauth_configured: boolean;
  user: AuthUser | null;
  csrf_token: string | null;
}

export interface LogoutResponse {
  logged_out: boolean;
}

export interface StreamErrorPayload {
  code: string;
  message: string;
  retryable?: boolean;
  retry_after_seconds?: number;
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
