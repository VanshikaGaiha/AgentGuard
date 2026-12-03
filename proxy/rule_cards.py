"""
Declarative Rule Card loader, validator, and safe expression evaluator.

Separates per-tool verification contracts (claims, types, bounds, evidence sources,
source precedence) from gateway execution logic so AgentGuard can enforce policies
across arbitrary MCP tools without hardcoding domain schemas in the proxy.
"""

import ast
import math
import operator
import re
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import yaml
from pydantic import BaseModel, Field, field_validator


class EntityKeySpec(BaseModel):
    """Schema constraint for the primary entity identifier of a rule card."""

    name: str = "applicant_id"
    pattern: str = r"^[A-Za-z0-9_-]+$"

    def validate_value(self, value: Any) -> str:
        if not isinstance(value, str) or not re.fullmatch(self.pattern, value):
            raise ValueError(
                f"Invalid {self.name}: '{value}' does not match pattern {self.pattern}"
            )
        return value


class SourcePrecedenceSpec(BaseModel):
    """Deterministic precedence rules for resolving multi-document evidence."""

    prefer_latest_date: bool = True
    conflict_strategy: Literal["escalate", "block"] = "escalate"
    authority_ranks: Dict[str, int] = Field(default_factory=dict)


class ClaimSpec(BaseModel):
    """Verification specification for a single factual tool argument."""

    name: str
    type: Literal["float", "int", "str"] = "float"
    evidence_source_type: str
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    allow_zero: bool = True
    tolerance: float = 0.0

    @field_validator("tolerance")
    @classmethod
    def _non_negative_tolerance(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("tolerance must be >= 0.0")
        return v

    def coerce_and_validate(self, raw_value: Any) -> Any:
        """Strictly validate and normalize an agent-supplied claim argument."""
        if self.type == "str":
            if not isinstance(raw_value, str) or not raw_value.strip():
                raise ValueError(f"{self.name} must be a non-empty string.")
            return raw_value.strip()

        if isinstance(raw_value, bool):
            raise TypeError(f"{self.name} must be numeric, not bool.")

        if self.type == "int":
            if isinstance(raw_value, float):
                if not math.isfinite(raw_value) or not raw_value.is_integer():
                    raise ValueError(f"{self.name} must be an exact integer.")
            try:
                val: Any = int(raw_value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{self.name} could not be parsed as int.") from exc
        else:
            try:
                val = float(raw_value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{self.name} could not be parsed as float.") from exc
            if not math.isfinite(val):
                raise ValueError(f"{self.name} must be finite.")

        if not self.allow_zero and val == 0:
            raise ValueError(f"{self.name} must be non-zero.")
        if self.min_value is not None and val < self.min_value:
            raise ValueError(f"{self.name}={val} is below minimum {self.min_value}.")
        if self.max_value is not None and val > self.max_value:
            raise ValueError(f"{self.name}={val} exceeds maximum {self.max_value}.")
        return val


class DerivedPreconditionSpec(BaseModel):
    """Policy check evaluated in code strictly on verified ground-truth values."""

    name: str
    expr: str
    on_fail: Literal["BLOCK", "ESCALATE"] = "BLOCK"
    reason: str


class ToolRuleSpec(BaseModel):
    """Rule card entry for a single gated tool."""

    risk_level: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "HIGH"
    description: str = ""
    claims: List[ClaimSpec]
    derived_preconditions: List[DerivedPreconditionSpec] = Field(default_factory=list)


class RuleCard(BaseModel):
    """Top-level declarative rule card for a verification domain."""

    domain: str
    version: str = "1.0"
    entity_key: EntityKeySpec = Field(default_factory=EntityKeySpec)
    source_precedence: SourcePrecedenceSpec = Field(default_factory=SourcePrecedenceSpec)
    tools: Dict[str, ToolRuleSpec]


_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_CMP_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _eval_ast_node(node: ast.AST, env: Dict[str, float]) -> Any:
    """Safely evaluate restricted arithmetic and comparison expressions."""
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError(f"Unknown variable '{node.id}' in derived precondition.")
        return float(env[node.id])
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_eval_ast_node(node.operand, env)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_ast_node(node.left, env)
        right = _eval_ast_node(node.right, env)
        if isinstance(node.op, ast.Div) and right == 0:
            raise ZeroDivisionError("Division by zero in derived precondition.")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.Compare):
        left = _eval_ast_node(node.left, env)
        for op, comparator in zip(node.ops, node.comparators):
            if type(op) not in _CMP_OPS:
                raise ValueError(f"Unsupported comparison operator: {type(op).__name__}")
            right = _eval_ast_node(comparator, env)
            if not _CMP_OPS[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        vals = [_eval_ast_node(v, env) for v in node.values]
        return all(vals) if isinstance(node.op, ast.And) else any(vals)
    raise ValueError(f"Unsupported AST node in expression: {type(node).__name__}")


def evaluate_derived_expression(expr: str, verified_values: Dict[str, Any]) -> bool:
    """Evaluate a declarative arithmetic/comparison rule safely without eval()."""
    numeric_env = {
        k: float(v)
        for k, v in verified_values.items()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    }
    tree = ast.parse(expr, mode="eval")
    result = _eval_ast_node(tree, numeric_env)
    return bool(result)


def load_rule_card(path: Path | str) -> RuleCard:
    """Load and strictly validate a YAML Rule Card from disk."""
    card_path = Path(path)
    raw = yaml.safe_load(card_path.read_text(encoding="utf-8"))
    return RuleCard.model_validate(raw)
