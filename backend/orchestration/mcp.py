"""Local stdio MCP bridge. Credentials belong to the operator process only."""

import os
from uuid import UUID

import httpx
from mcp.server.mcpserver import MCPServer

from .contracts import Kind, Start, Summary


def create_server(token: str) -> MCPServer:
    if not token.strip():
        raise ValueError("Set MCP_ACCESS_TOKEN")
    server = MCPServer(
        "ResolveFlow workflows",
        instructions="Start, inspect or resume approved runs. Human review is handled separately.",
    )

    async def call(method: str, path: str, body: dict | None = None) -> dict:
        try:
            async with httpx.AsyncClient(
                base_url="http://127.0.0.1:8000",
                headers={"Authorization": "Bearer " + token},
                trust_env=False,
                timeout=10,
                follow_redirects=False,
            ) as client:
                response = await client.request(method, "/workflows" + path, json=body)
                if response.status_code != 200:
                    return {
                        "error": "Request denied or unavailable",
                        "status": response.status_code,
                    }
                summary = Summary.model_validate(response.json())
                return summary.model_dump(mode="json", exclude={"fingerprint"})
        except (httpx.HTTPError, ValueError):
            return {"error": "Workflow API unavailable"}

    @server.tool()
    async def start_workflow(kind: Kind, source_id: int) -> dict:
        """Start or retrieve one support ticket or invoice workflow."""
        return await call(
            "POST", "", Start(kind=kind, source_id=source_id).model_dump()
        )

    @server.tool()
    async def workflow_status(run_id: UUID) -> dict:
        """Read workflow status without document contents."""
        return await call("GET", f"/{run_id}")

    @server.tool()
    async def resume_workflow(run_id: UUID) -> dict:
        """Resume a previously approved workflow."""
        return await call("POST", f"/{run_id}/resume")

    return server


if __name__ == "__main__":
    create_server(os.getenv("MCP_ACCESS_TOKEN", "")).run(transport="stdio")
