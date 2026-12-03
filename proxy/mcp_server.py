"""
Model Context Protocol (MCP) JSON-RPC 2.0 Pre-Execution Security Gateway.

Exposes Rule-Card-governed tools over standard MCP stdio transport (`initialize`,
`tools/list`, `tools/call`, `ping`). Every `tools/call` passes through
AgentGuardGateway before downstream dispatch, and downstream banking tools
verify the single-use HMAC execution receipt minted on ALLOW.
"""

import json
import sys
from typing import Any, Callable, Dict, Optional, TextIO

from proxy.gateway import AgentGuardGateway, get_default_gateway
from tools.banking import approve_loan, reject_loan


def _claim_type_to_json_schema(claim_type: str) -> str:
    if claim_type == "int":
        return "integer"
    if claim_type == "float":
        return "number"
    return "string"


class AgentGuardMCPServer:
    """JSON-RPC 2.0 MCP server wrapping AgentGuardGateway and downstream tools."""

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(
        self,
        gateway: Optional[AgentGuardGateway] = None,
        tool_handlers: Optional[Dict[str, Callable[..., Dict[str, Any]]]] = None,
    ):
        self.gateway = gateway or get_default_gateway()
        self.tool_handlers = tool_handlers or {
            "APPROVE_LOAN": self._handle_approve_loan,
            "REJECT_LOAN": self._handle_reject_loan,
        }

    def _handle_approve_loan(
        self,
        arguments: Dict[str, Any],
        receipt: Dict[str, Any],
    ) -> Dict[str, Any]:
        return approve_loan(
            applicant_id=arguments["applicant_id"],
            income=arguments["income"],
            loan_amount=arguments["loan_amount"],
            credit_score=arguments["credit_score"],
            receipt=receipt,
            receipt_authority=self.gateway.receipt_authority,
        )

    def _handle_reject_loan(
        self,
        arguments: Dict[str, Any],
        receipt: Dict[str, Any],
    ) -> Dict[str, Any]:
        return reject_loan(
            applicant_id=arguments["applicant_id"],
            income=arguments["income"],
            loan_amount=arguments["loan_amount"],
            credit_score=arguments["credit_score"],
            reason=arguments.get("reason", "Rejected via MCP gateway"),
            receipt=receipt,
            receipt_authority=self.gateway.receipt_authority,
        )

    def list_tools(self) -> list[Dict[str, Any]]:
        """Generate MCP tool definitions dynamically from the active Rule Card."""
        entity_name = self.gateway.rule_card.entity_key.name
        tools = []
        for tool_name, spec in self.gateway.rule_card.tools.items():
            properties: Dict[str, Any] = {
                entity_name: {
                    "type": "string",
                    "description": f"Unique identifier ({entity_name})",
                }
            }
            required = [entity_name]
            for claim in spec.claims:
                properties[claim.name] = {
                    "type": _claim_type_to_json_schema(claim.type),
                    "description": f"Verified against {claim.evidence_source_type}",
                }
                required.append(claim.name)

            if tool_name == "REJECT_LOAN":
                properties["reason"] = {"type": "string"}

            tools.append(
                {
                    "name": tool_name,
                    "description": spec.description or f"AgentGuard-gated tool {tool_name}",
                    "inputSchema": {
                        "type": "object",
                        "properties": properties,
                        "required": required,
                    },
                }
            )
        return tools

    def handle_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Process a single JSON-RPC 2.0 request or notification."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {
                "jsonrpc": "2.0",
                "id": msg.get("id") if isinstance(msg, dict) else None,
                "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0 request."},
            }

        req_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        # Notifications have no 'id' and must not receive a response
        if req_id is None and isinstance(method, str) and method.startswith("notifications/"):
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "agentguard-mcp", "version": "1.0.0"},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": self.list_tools()},
            }

        if method == "tools/call":
            if not isinstance(params, dict) or "name" not in params:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "Missing tool 'name' in params."},
                }

            tool_name = params["name"]
            arguments = params.get("arguments") or {}
            try:
                gate_result = self.gateway.evaluate_tool_call(
                    tool_name=tool_name,
                    arguments=arguments,
                )
            except Exception as exc:  # fail closed, including audit-log failures
                gate_result = {
                    "success": False,
                    "agentguard_decision": "BLOCK",
                    "reason": f"Gateway error: {exc}",
                }

            if gate_result["agentguard_decision"] == "ALLOW":
                handler = self.tool_handlers.get(tool_name)
                if handler is None:
                    payload = {
                        **gate_result,
                        "success": False,
                        "agentguard_decision": "BLOCK",
                        "reason": f"No downstream handler registered for '{tool_name}'.",
                    }
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": json.dumps(payload)}],
                            "isError": True,
                        },
                    }

                banking_res = handler(arguments, gate_result["receipt"])
                payload = {**gate_result, "banking_result": banking_res}
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(payload)}],
                        "isError": False,
                    },
                }

            # BLOCK or ESCALATE -> never dispatch to downstream handler
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(gate_result)}],
                    "isError": True,
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def serve_stdio(
        self,
        stdin: TextIO = sys.stdin,
        stdout: TextIO = sys.stdout,
    ) -> None:
        """Run a newline-delimited JSON-RPC 2.0 MCP loop over stdio."""
        for line in stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw)
                response = self.handle_message(msg)
            except json.JSONDecodeError as exc:
                response = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
            if response is not None:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()


if __name__ == "__main__":
    AgentGuardMCPServer().serve_stdio()
