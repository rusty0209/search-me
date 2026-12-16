# MCP server

`searchme_kb.mcp` is a separate Model Context Protocol server for the same public
knowledge base used by the HTTP API and frontend. It uses the official Python MCP SDK
(`mcp`), exposes six tools over stdio, and reuses `RAGService` and
`InvestigationAgent`. It does not import the frontend or call the FastAPI app.

## Architecture

```
MCP-compatible client
        |
        | stdio (official Python MCP SDK / FastMCP)
        v
searchme_kb.mcp.server
  six typed tools, Pydantic input/output models, ToolError mapping
        |
        v
searchme_kb.mcp.service.CandidateKnowledgeTools
  validates inputs
  forces visibilities=("public",) on every retrieval and investigation call
  maps service results into stripped structured records
        |
        +--> RAGService.search
        |      -> HybridRetriever
        |      -> dense retrieval (semantic)
        |      -> BM25 keyword retrieval
        |      -> weighted reciprocal rank fusion
        |      -> optional rewrite and rerank
        |
        +--> InvestigationAgent.investigate
               -> existing deterministic investigate workflow
               -> retrieve, select/reject, cross-check, assess, report, trace
        |
        v
configured VectorStore (Qdrant in normal use; in-memory store in tests)
```

The MCP package is under `src/searchme_kb/mcp/`:

- `server.py` registers tools with `FastMCP` and runs stdio.
- `service.py` contains the testable tool implementations and privacy boundary.
- `models.py` defines validated inputs and structured outputs.
- `errors.py` separates invalid input, not-found, and service failures.

## Privacy boundary

Every tool forces a public visibility filter before retrieval:

- `search_candidate_knowledge`, `get_evidence`, and `investigate_candidate` add
  `visibilities=("public",)` to the existing filters. This holds even when the process
  has `ALLOW_PRIVATE_DOCUMENTS=true` for another surface.
- Project, catalog, and profile tools call service methods that already select public
  records only.
- Tool responses omit local `source_path` bookkeeping. Retrieved records keep public
  source URLs, titles, document IDs, evidence grades, and claim status.
- No API keys, ingest token, Qdrant credential, or LLM credential is returned.
- Search and tool responses never call the answer-generation endpoint. The investigation
  tool uses the existing extractive agent, not an LLM-authored biography.

## Tools

| Tool | Inputs | Output |
| --- | --- | --- |
| `search_candidate_knowledge` | `query`, `mode` (`hybrid`, `semantic`, `keyword`), `top_k`, optional `project_id`, metadata filters | `SearchKnowledgeOutput` with ranked passages, source metadata, mode, scores, retrieval summary |
| `get_project_details` | `project_id` (full or unique short ID) | `ProjectDetailsOutput` with project metadata and source passages |
| `get_evidence` | `claim`, `technology`, or both; optional `project_id`, `doc_types`, `evidence_grades`, `limit` | `EvidenceOutput` with supporting passages and claim/evidence metadata |
| `investigate_candidate` | `question`, `top_k_per_question`, `max_subquestions`, optional metadata filters | `InvestigationOutput` with answer, citations, assessment, evidence, trace and counts |
| `list_projects` | optional text `query` | `ProjectCatalogOutput` with public projects |
| `get_professional_profile` | none | `ProfessionalProfileOutput` grouped by public record type |

`semantic` restricts retrieval to the dense list. `keyword` restricts it to BM25.
`hybrid` keeps the existing weighted reciprocal rank fusion. Reranking and query rewrite
still follow their existing settings.

### Validation and errors

Inputs use Pydantic models with length, range and enum checks. Known document and
evidence values are validated against the corpus vocabulary. Errors are returned as MCP
`ToolError` values with a concise message:

- invalid arguments: field path and validation reason;
- missing record: `project not found: <id>`;
- backend failure: a fixed operation-level message with no credentials or stack trace.

A dense retriever can return nearest public neighbours for a query that has no exact
match. An empty result implies no selected record, not proof that an experience did not
occur.

## Install

From the repository root:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[mcp,qdrant,embeddings]"
```

Index the knowledge base with the same embedding configuration the MCP process will use:

```bash
PYTHONPATH=src python3 -m searchme_kb ingest --knowledge knowledge --prune
```

The MCP server reads the same `QDRANT_*` and `EMBEDDING_*` environment variables as the
API. No separate database or copy of the corpus is created.

## Client setup

### Claude Desktop or compatible JSON configuration

Use an absolute path to the installed executable. Add only the environment needed by your
deployment.

```json
{
  "mcpServers": {
    "search-me": {
      "command": "/absolute/path/to/search-me/.venv/bin/searchme-mcp",
      "env": {
        "QDRANT_URL": "https://your-qdrant-endpoint",
        "QDRANT_API_KEY": "<from-your-secret-store>",
        "QDRANT_COLLECTION": "search_me_chunks",
        "EMBEDDING_PROVIDER": "hashing",
        "EMBEDDING_MODEL": "hashing-256",
        "EMBEDDING_DIM": "256"
      }
    }
  }
}
```

If Qdrant does not require a key, omit `QDRANT_API_KEY`. Keep real credentials in the
client's secret configuration, never in this repository.

### Generic stdio client

```json
{
  "command": "/absolute/path/to/search-me/.venv/bin/python",
  "args": ["-m", "searchme_kb.mcp"],
  "env": {
    "QDRANT_URL": "https://your-qdrant-endpoint",
    "QDRANT_COLLECTION": "search_me_chunks",
    "EMBEDDING_PROVIDER": "hashing",
    "EMBEDDING_MODEL": "hashing-256",
    "EMBEDDING_DIM": "256"
  }
}
```

The server writes protocol messages on stdout. Do not wrap it in a command that prints
banners or logs to stdout.

## Example tool calls

These are JSON-RPC `tools/call` requests as an MCP client sends them. The server uses
stdio, so a client performs initialization before these calls.

Search with keyword mode and a project filter:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "search_candidate_knowledge",
    "arguments": {
      "query": "hybrid retrieval",
      "mode": "keyword",
      "top_k": 5,
      "project_id": "rrf-hybrid-search"
    }
  }
}
```

Get one project record:

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/call",
  "params": {
    "name": "get_project_details",
    "arguments": {"project_id": "query-rewrite"}
  }
}
```

Find evidence for a technology:

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "get_evidence",
    "arguments": {"technology": "BM25", "limit": 5}
  }
}
```

Investigate a job description or question:

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "method": "tools/call",
  "params": {
    "name": "investigate_candidate",
    "arguments": {
      "question": "Which documented projects used hybrid retrieval, and what evidence exists for production use?",
      "top_k_per_question": 4,
      "max_subquestions": 6
    }
  }
}
```

List projects and profile records:

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "method": "tools/call",
  "params": {"name": "list_projects", "arguments": {"query": "retrieval"}}
}
```

```json
{
  "jsonrpc": "2.0",
  "id": 6,
  "method": "tools/call",
  "params": {"name": "get_professional_profile", "arguments": {}}
}
```

Successful calls return the structured object alongside MCP text content. The exact
records depend on the indexed corpus and configured store.

## Tests and limits

`tests/test_mcp_tools.py` calls all six registered tools through the MCP SDK with an
in-memory vector store, a hashing embedder, public and private fixture documents, and a
global private-access setting. It verifies structured output, validation errors, missing
projects, public-only retrieval, and the private-project boundary.

The tests do not connect to a live Qdrant instance, call an external LLM, or exercise a
third-party MCP client. Those remain deployment checks.
