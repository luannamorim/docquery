from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False)

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection: str = "documents"
    qdrant_api_key: SecretStr | None = None

    # Embedding
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_dimension: int = 384

    # Reranker
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_top_k: int = 8
    reranker_score_threshold: float = -5.0

    # Retrieval
    retrieval_top_k: int = 20

    # Chunking
    chunk_size: int = 1024
    chunk_overlap: int = 100
    chunker_strategy: Literal["markdown", "recursive", "semantic"] = "markdown"
    # SemanticChunker params (only used when chunker_strategy="semantic")
    semantic_breakpoint_threshold_type: Literal[
        "percentile", "standard_deviation", "interquartile", "gradient"
    ] = "percentile"
    semantic_breakpoint_threshold_amount: float = 95.0

    # Docling parsing
    # docling_enabled gates the whole Docling path: when False, load_document
    # dispatches through LOADERS exactly as before and the docling package is
    # never imported. .txt and .md always stay on the legacy path — Docling has
    # no plain-text backend, and the markdown path carries frontmatter parsing
    # and heading promotion that must not regress.
    docling_enabled: bool = False
    # OCR runs only over bitmap regions, so native-text PDFs pay no extra cost.
    docling_ocr_enabled: bool = True
    # RapidOCR (bundled with docling, torch backend) uses a single language per
    # run; extra values are ignored. "en" selects the PP-OCRv6 recognizer, whose
    # character set also covers Portuguese diacritics, so one model serves both
    # languages. It is also the recognizer the Docker image prefetches — a
    # script-family value such as "latin" resolves to a different (PP-OCRv4)
    # checkpoint that is not in the image and would fail offline.
    docling_ocr_langs: list[str] = ["en"]
    # TableFormer structure recovery. CPU-heavy — disable for text-only corpora.
    docling_table_structure: bool = True
    # Conversion limits. Exceeding any of these fails the document with a clear
    # error instead of exhausting memory on a hostile or oversized input.
    docling_max_file_mb: int = 50
    docling_max_pages: int = 200
    docling_timeout_seconds: float = 300.0
    # Local model weights, set in the Docker image so conversion never reaches
    # the network at runtime. Also read natively by docling from the same env var.
    docling_artifacts_path: Path | None = None

    # Heading promotion for non-markdown procedural docs.
    # Patterns that match at line start are rewritten as "## ..." so the
    # markdown pipeline can extract them as sections.
    heading_patterns: list[str] = [
        r"^Passo \d+[:.]",
        r"^Step \d+[:.]",
    ]

    # Context expansion — fetch N neighbor chunks on each side of each reranked result
    context_expansion_window: int = 1

    # Ingest hardening — only paths under this root are accepted by /ingest;
    # symlinks pointing outside the root are filtered.
    ingest_root: Path = Path("docs")

    # Remote ingest sources (sharepoint:// and gdrive:// URIs)
    # Allowlist for /ingest, the counterpart of ingest_root for remote URIs. An
    # empty list is fail-closed: the API accepts no remote URI at all, so a
    # caller cannot make the server pull arbitrary sites from the tenant. The
    # CLI is unrestricted — it is already an operator-level entry point.
    ingest_allowed_source_prefixes: list[str] = []
    # Per-file download ceiling. Files above it are skipped, not fatal.
    source_max_file_mb: int = 50
    # SharePoint via Microsoft Graph, client credentials. Separate from the API's
    # own Entra ID app registration: this one is a confidential client that reads
    # documents, that one only validates callers' tokens.
    sharepoint_tenant_id: str = ""
    sharepoint_client_id: str = ""
    sharepoint_client_secret: SecretStr | None = None
    # Google Drive service account. A path to the JSON key rather than the JSON
    # itself, so the credential is mounted as a file and never sits in the
    # environment where any subprocess could read it.
    gdrive_service_account_file: Path | None = None

    # Auth (Azure Entra ID)
    # Opt-in like docling_enabled: the demo corpus and quickstart run without a
    # tenant. When False there is no identity to enforce, so retrieval is
    # unrestricted; production deployments must set AUTH_ENABLED=true.
    auth_enabled: bool = False
    # Not secrets — tenant and client (application) ID are public identifiers.
    # There is no client secret: the API validates tokens, it never requests them.
    azure_tenant_id: str = ""
    azure_client_id: str = ""
    # App role → sector (the top-level folder it may read). JSON in .env:
    # [["sector.rh", "rh"]]. A token's sectors are the union of its mapped
    # roles; a token with no mapped role reads nothing. Folders everyone may
    # read are an ordinary sector whose role is granted to every employee.
    auth_role_sector_map: list[tuple[str, str]] = []
    # The app role that may run ingestion. Separate from the sector roles: those
    # say what a caller may *read*, this says they may rebuild what everyone
    # reads. Configurable because an Entra role value cannot carry every name a
    # tenant already uses.
    auth_admin_role: str = "docquery.admin"
    # The browser app's own registration (type SPA), separate from
    # azure_client_id: that one names this API as a token audience, this one is
    # the public client that obtains tokens for it. Served to the browser by
    # GET /config so one image can be configured per environment. Also not a
    # secret — a public client has none by definition.
    frontend_client_id: str = ""
    # Whether the API serves the browser client at all. Off for an API-only
    # deployment (another client, or a proxy serving its own front): the SPA is
    # not mounted and GET /config — which exists only for it — answers 404, so
    # /health is left as the one open endpoint.
    frontend_enabled: bool = True
    # What the browser calls this deployment. Served to the client rather than
    # compiled into the bundle so one image can carry any company's name.
    app_name: str = "docquery"
    # Clock skew tolerance for exp/nbf/iat. Without it, container clock drift
    # produces intermittent 401s that are hard to diagnose.
    auth_leeway_seconds: int = 60
    # Development only: with auth off, every request acts as this one user, so
    # history and feedback have an owner on a machine with no Entra login.
    # Anyone who reaches the port *is* this user — publish it on localhost
    # only. Its owner id is "local:<name>", which no Entra oid (a GUID) can
    # equal. Rejected alongside auth_enabled: there, the token decides.
    auth_local_user: str = ""

    # Conversation history
    # Opt-in like auth_enabled and docling_enabled: the quickstart and the eval
    # runner have no MySQL, and a stateless /query stays the default. History is
    # owned by the token's `oid`, so it also requires auth_enabled — an
    # unauthenticated deployment has no identity to attach a conversation to,
    # unless auth_local_user names one.
    history_enabled: bool = False
    history_dsn: str = ""
    # How many earlier questions the follow-up rewrite may see. Bounded because
    # the rewrite is one LLM call whose prompt grows with the conversation, and
    # a reference more than a few turns back is rare enough not to pay for.
    history_context_turns: int = 6
    # Retention is deliberately unbounded: the corpus is contractual and the
    # audit trail is expected to outlive the conversation. Erasure is on demand
    # through DELETE /conversations/{id}, which is what the right to erasure
    # (LGPD art. 18) actually requires.

    # Outdated-document reports ("está desatualizado"). Records only — no
    # effect on retrieval, no warning during Q&A, no re-ingest trigger: the
    # report exists so a person reviews the document at its source. Shares the
    # MySQL behind history_dsn but not history_enabled — the two features
    # toggle apart.
    feedback_enabled: bool = False

    # Ingest task store
    task_ttl_seconds: int = 3600
    task_max_size: int = 1000

    # Language of the answer. Empty (the default) tells the model to reply in
    # the language the question was asked in, which is right when the corpus and
    # the readers do not share one — an English contract read by Portuguese
    # speakers should still answer in Portuguese. Set it (e.g. "pt-BR") to fix
    # the language regardless of the question; it also selects the wording of
    # the refusals that never reach the model.
    answer_language: str = ""

    # Logging. INFO by default because that is the level the access decisions
    # are logged at ("Query authorized for sectors=..."), and uvicorn leaves the
    # root logger at WARNING, which would drop them.
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Guard
    guard_max_query_length: int = 2000

    # Rate limit / body cap
    rate_limit_requests_per_minute: int = 60
    # Honour X-Forwarded-For when deciding who a request belongs to. Off by
    # default because the header is caller-supplied: trusting it unconditionally
    # would let anyone escape the limit by inventing an address per request.
    # Turn it on ONLY where a reverse proxy you control sets it — and then it is
    # required, since otherwise every client shares the proxy's address and the
    # limit throttles the whole deployment as one caller.
    rate_limit_trust_forwarded_for: bool = False
    request_max_body_bytes: int = 1_048_576

    # LLM
    openai_api_key: SecretStr = SecretStr("")
    openai_timeout_seconds: float = 30.0
    openai_max_retries: int = 2
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1024
    llm_price_input_per_1m: float = 0.15
    llm_price_output_per_1m: float = 0.60
    # Follow-up rewriting. Small on purpose: the output is one question, and a
    # generous ceiling here would let a rewrite run long enough to become an
    # answer.
    contextualize_max_tokens: int = 120

    # Splitting a question that asks for two unrelated things. Off by default:
    # it costs an LLM call on every question, including the simple ones that
    # gain nothing from it — and having the switch is what lets the eval measure
    # the feature against its own absence.
    query_decompose_enabled: bool = False
    # Each part costs its own retrieval and rerank, so the ceiling is the cost
    # ceiling. Three covers the compound questions people actually ask.
    query_decompose_max_parts: int = 3
    query_decompose_max_tokens: int = 160
    # Ceiling on the merged context across all parts. Without it, three parts of
    # reranker_top_k would triple the prompt — and the expansion window
    # multiplies whatever lands here by three again.
    query_decompose_max_contexts: int = 8

    # Preferring the document a question names. On by default, unlike the
    # decomposition above: it costs no LLM call and no extra retrieval, only a
    # set intersection over terms the index already holds. The switch exists so
    # the eval can measure it against its own absence, and so a deployment whose
    # file names are meaningless (scan_001.pdf) can turn off a signal that would
    # only add noise.
    query_document_affinity_enabled: bool = True

    # PII redaction at ingest and persistence. Opt-in like docling_enabled. CPF,
    # CNPJ (numeric and alphanumeric), email and BR phone become typed
    # placeholders ([CPF], ...) before anything is embedded, indexed, stored or
    # logged. Replacement, never removal — a passage with a silent hole would
    # still read as the document's own words. Proper names need NER and are out
    # of scope. Enabling it changes chunk text and therefore point IDs: reingest.
    pii_redaction_enabled: bool = False

    # Emphasis extraction from PDF highlights. Opt-in like docling_enabled.
    # Yellow/green fills (Word exports) and /Highlight annotations become
    # extra lexical terms and chunk metadata; the stored passage stays exactly
    # what the document says. On the legacy PDF path a full-line CAPS yellow
    # highlight is promoted to a heading before chunking; on the Docling path
    # headings come from layout analysis instead.
    emphasis_extraction_enabled: bool = False

    # Red-box regions inside screenshots, OCR'd into the lexical index.
    # Opt-in like emphasis_extraction_enabled. Costs one OCR pass per red box
    # per embedded image; results are lexical terms and metadata only, never
    # cited text. Uses the RapidOCR weights the Docker image already
    # prefetches and the language policy from docling_ocr_langs, but does not
    # require docling_enabled — image extraction is pypdf and OCR is direct.
    image_emphasis_enabled: bool = False

    @field_validator(
        "docling_artifacts_path", "gdrive_service_account_file", mode="before"
    )
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        """Treat an empty env var as "not configured" for optional paths.

        Path("") is Path("."), which is truthy, so the guards that check these
        fields would pass and the failure would surface much later as an
        IsADirectoryError on ".". Empty strings for str and SecretStr fields are
        already falsy, so only paths need this.
        """
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _check_embedding_dimension(self) -> "Settings":
        """Fail fast when the dimension does not match a known model.

        Qdrant accepts any vector of the declared collection size, so a
        mismatch surfaces as silently broken search, not an error. Unknown
        models pass — the table cannot know every model, and an unknown one
        is the operator's responsibility.
        """
        known = {
            "all-MiniLM-L6-v2": 384,
            "sentence-transformers/all-MiniLM-L6-v2": 384,
            "intfloat/multilingual-e5-small": 384,
            "intfloat/multilingual-e5-base": 768,
            "intfloat/multilingual-e5-large": 1024,
            "BAAI/bge-m3": 1024,
        }
        expected = known.get(self.embedding_model)
        if expected is not None and self.embedding_dimension != expected:
            raise ValueError(
                f"embedding_model {self.embedding_model!r} produces "
                f"{expected}-dim vectors, not {self.embedding_dimension}; "
                "recreate the collection after changing either"
            )
        return self

    @model_validator(mode="after")
    def _check_history_config(self) -> "Settings":
        """Fail fast when history is on but cannot work.

        A conversation is owned by a token's oid, so without auth there is no
        owner — every conversation would be readable by whoever guessed its id.
        Booting into that state is worse than not booting. auth_local_user is
        the one explicit way to name an owner without a token.
        """
        if self.history_enabled:
            if not self.history_dsn:
                raise ValueError("history_enabled requires history_dsn")
            if not (self.auth_enabled or self.auth_local_user):
                raise ValueError(
                    "history_enabled requires auth_enabled or auth_local_user: "
                    "a conversation is owned by the token's oid, and without "
                    "one it has no owner"
                )
        return self

    @model_validator(mode="after")
    def _check_feedback_config(self) -> "Settings":
        """Fail fast when feedback is on but cannot work.

        A report is deduplicated by the token's oid and read back by sector,
        so without auth there is neither a reporter nor a compartment to scope
        the list by.
        """
        if self.feedback_enabled:
            if not self.history_dsn:
                raise ValueError(
                    "feedback_enabled requires history_dsn: reports share the "
                    "MySQL that conversation history uses"
                )
            if not (self.auth_enabled or self.auth_local_user):
                raise ValueError(
                    "feedback_enabled requires auth_enabled or auth_local_user: "
                    "a report is deduplicated by the token's oid and listed by "
                    "sector"
                )
        return self

    @model_validator(mode="after")
    def _check_auth_config(self) -> "Settings":
        """Fail fast when auth is on but unconfigured.

        Without this the API would boot with auth_enabled=True and no tenant,
        rejecting every token — or worse, appear protected while validating
        against an empty issuer.
        """
        if self.auth_enabled and not (self.azure_tenant_id and self.azure_client_id):
            raise ValueError(
                "auth_enabled requires azure_tenant_id and azure_client_id"
            )
        if self.auth_enabled and self.auth_local_user:
            raise ValueError(
                "auth_local_user applies only with auth_enabled=false: with "
                "auth on, the token decides who the caller is"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
