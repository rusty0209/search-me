from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp.exceptions import ToolError

from conftest import write_doc
from searchme_kb.embeddings import build_embedder
from searchme_kb.mcp.server import build_server
from searchme_kb.pipeline import ingest
from searchme_kb.rag.service import RAGService

TOOL_NAMES = {
    "search_candidate_knowledge",
    "get_project_details",
    "get_evidence",
    "investigate_candidate",
    "list_projects",
    "get_professional_profile",
}


def _add_technologies(path: Path, values: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    block = "technologies:\n" + "".join(f"  - {value}\n" for value in values)
    text = text.replace("\n---\n\n", "\n" + block + "---\n\n", 1)
    path.write_text(text, encoding="utf-8")


def build_root(root: Path) -> None:
    alpha = write_doc(
        root,
        "alpha.md",
        "# Retrieval\n\n"
        "Alpha hybrid retrieval combines dense vectors and BM25 keyword scoring.\n\n"
        "# Ranking\n\n"
        "Reciprocal rank fusion merges ranked lists from both retrievers.\n",
        doc_id="project.alpha",
        title="Alpha Retrieval",
        doc_type="project",
        evidence_grade="production",
        claim_status="verified",
    )
    _add_technologies(alpha, ["BM25", "Python"])
    write_doc(
        root,
        "experience.md",
        "# Role\n\nRusty worked as a machine learning engineer on enterprise search.\n",
        doc_id="experience.ml",
        title="Machine Learning Engineer",
        doc_type="professional_experience",
        evidence_grade="production",
        claim_status="verified",
    )
    write_doc(
        root,
        "education.md",
        "# Education\n\nGraduate coursework in applied agentic AI.\n",
        doc_id="education.agentic-ai",
        title="Applied Agentic AI",
        doc_type="education",
        evidence_grade="coursework",
        claim_status="user_provided",
    )
    private = write_doc(
        root,
        "private.md",
        "# Private\n\nprivateomega should never be exposed by MCP tools.\n",
        doc_id="project.private",
        title="Private Search Project",
        doc_type="project",
        evidence_grade="production",
        claim_status="verified",
    )
    private.write_text(
        private.read_text(encoding="utf-8").replace("visibility: public", "visibility: private"),
        encoding="utf-8",
    )


@pytest.fixture
def mcp_server(tmp_path, settings, store, ledger):
    root = tmp_path / "knowledge"
    root.mkdir()
    build_root(root)
    ingest(root, settings=settings, store=store, ledger=ledger, include_private=True)
    # Even with private retrieval enabled globally, every MCP tool must force public.
    service_settings = replace(settings, allow_private=True)
    service = RAGService(
        service_settings,
        store,
        build_embedder(service_settings),
        knowledge_dir=str(root),
    )
    return build_server(service=service)


def call_tool(server, name: str, arguments: dict) -> dict:
    result = asyncio.run(server.call_tool(name, arguments))
    assert isinstance(result, tuple), result
    _content, structured = result
    assert isinstance(structured, dict)
    return structured


def test_server_registers_all_six_tools(mcp_server):
    tools = asyncio.run(mcp_server.list_tools())
    names = {tool.name for tool in tools}
    assert TOOL_NAMES <= names
    assert all(tool.outputSchema for tool in tools)


def test_stdio_client_can_initialize_and_list_tools():
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ)
    env.update({
        "PYTHONPATH": str(root / "src"),
        "INDEX_DIR": tempfile.mkdtemp(prefix="searchme-mcp-index-"),
        "EMBEDDING_PROVIDER": "hashing",
        "EMBEDDING_MODEL": "hashing-64",
        "EMBEDDING_DIM": "64",
    })
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "searchme_kb.mcp"],
        env=env,
    )

    async def list_tools():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await session.list_tools()

    tools = asyncio.run(list_tools())
    assert TOOL_NAMES <= {tool.name for tool in tools.tools}


def test_search_candidate_knowledge_supports_three_modes_and_public_only(mcp_server):
    for mode in ("hybrid", "semantic", "keyword"):
        payload = call_tool(
            mcp_server,
            "search_candidate_knowledge",
            {"query": "hybrid retrieval BM25", "mode": mode, "top_k": 5},
        )
        assert payload["mode"] == mode
        assert payload["count"] >= 1
        assert payload["results"][0]["source"]["doc_id"] == "project.alpha"
        assert payload["retrieval"]["mode"] == mode
    private = call_tool(
        mcp_server,
        "search_candidate_knowledge",
        {"query": "privateomega"},
    )
    assert all(
        item["source"]["doc_id"] != "project.private" for item in private["results"]
    )


def test_get_project_details_returns_a_public_record(mcp_server):
    payload = call_tool(mcp_server, "get_project_details", {"project_id": "alpha"})
    assert payload["project"]["doc_id"] == "project.alpha"
    assert payload["passage_count"] >= 1
    assert payload["passages"][0]["passage"]
    assert "source_path" not in payload["passages"][0]

    with pytest.raises(ToolError, match="project not found"):
        call_tool(mcp_server, "get_project_details", {"project_id": "private"})


def test_get_evidence_accepts_claim_or_technology(mcp_server):
    claim = call_tool(
        mcp_server,
        "get_evidence",
        {"claim": "dense vectors", "limit": 5},
    )
    assert claim["count"] >= 1
    assert claim["results"][0]["source"]["doc_id"] == "project.alpha"

    technology = call_tool(
        mcp_server,
        "get_evidence",
        {"technology": "BM25", "limit": 5},
    )
    assert technology["count"] >= 1
    assert technology["results"][0]["source"]["doc_id"] == "project.alpha"

    private = call_tool(
        mcp_server,
        "get_evidence",
        {"claim": "privateomega", "limit": 5},
    )
    assert all(
        item["source"]["doc_id"] != "project.private" for item in private["results"]
    )
    assert "should never be exposed by MCP tools" not in json.dumps(private)

    with pytest.raises(ToolError, match="provide claim or technology"):
        call_tool(mcp_server, "get_evidence", {"limit": 5})


def test_investigate_candidate_returns_assessment_and_trace(mcp_server):
    payload = call_tool(
        mcp_server,
        "investigate_candidate",
        {
            "question": "Did Rusty work on hybrid retrieval with BM25?",
            "max_subquestions": 3,
            "top_k_per_question": 3,
        },
    )
    assert payload["status"] in {"answered", "partial", "insufficient_evidence"}
    assert payload["question"].startswith("Did Rusty")
    assert "assessment" in payload and "trace" in payload
    assert "counts" in payload and "evidence" in payload
    dumped = json.dumps(payload)
    assert "privateomega" not in dumped
    assert "project.private" not in dumped

    private_question = call_tool(
        mcp_server,
        "investigate_candidate",
        {"question": "What evidence exists for privateomega?", "max_subquestions": 2},
    )
    private_dump = json.dumps(private_question)
    assert "should never be exposed by MCP tools" not in private_dump
    assert "project.private" not in private_dump


def test_list_projects_returns_catalog_and_filters(mcp_server):
    catalog = call_tool(mcp_server, "list_projects", {})
    assert catalog["count"] == 1
    assert catalog["projects"][0]["doc_id"] == "project.alpha"

    matched = call_tool(mcp_server, "list_projects", {"query": "BM25"})
    assert matched["count"] == 1

    private = call_tool(mcp_server, "list_projects", {"query": "private"})
    assert private["count"] == 0


def test_get_professional_profile_returns_structured_public_profile(mcp_server):
    payload = call_tool(mcp_server, "get_professional_profile", {})
    assert payload["name"] == "Rusty Parker"
    assert [item["doc_id"] for item in payload["experience"]] == ["experience.ml"]
    assert [item["doc_id"] for item in payload["education"]] == ["education.agentic-ai"]
    assert [item["doc_id"] for item in payload["projects"]] == ["project.alpha"]
    assert "BM25" in payload["documented_technologies"]
    dumped = json.dumps(payload)
    assert "project.private" not in dumped
    assert "privateomega" not in dumped


def test_search_input_validation_is_reported_as_a_tool_error(mcp_server):
    with pytest.raises(ToolError):
        call_tool(
            mcp_server,
            "search_candidate_knowledge",
            {"query": "retrieval", "top_k": 0},
        )
