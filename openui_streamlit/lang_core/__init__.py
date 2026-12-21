"""OpenUI Lang 1.0 core parser, evaluator, state store, query manager, and prompt generator."""

from .ast_nodes import is_ast_node, is_element_node, walk_ast
from .builtins import BUILTIN_CALLS, BUILTINS, ParamDef
from .data_sources import data_sources
from .evaluator import evaluate, evaluate_element_props, evaluate_root, is_action_plan, is_reactive_assign
from .merge import merge_statements
from .parser import (
    StreamParser,
    compile_schema,
    create_parser,
    create_streaming_parser,
    parse,
    strip_comments,
    strip_fences,
)
from .prompt import generate_system_prompt
from .query_manager import McpToolError, QueryManager, ToolNotFoundError
from .repair import auto_repair_program, build_repair_prompt, suggest_local_patch
from .runtime import RendererRuntime, parse_message, parse_response_bundle, resolve_state_field, unwrap_field_value
from .serialize import json_to_openui, serialize_ast_node
from .store import StateStore
from .validation import parse_structured_rules, validate_field

__all__ = [
    "BUILTIN_CALLS",
    "BUILTINS",
    "McpToolError",
    "ParamDef",
    "QueryManager",
    "RendererRuntime",
    "StateStore",
    "StreamParser",
    "ToolNotFoundError",
    "auto_repair_program",
    "build_repair_prompt",
    "compile_schema",
    "create_parser",
    "create_streaming_parser",
    "data_sources",
    "evaluate",
    "evaluate_element_props",
    "evaluate_root",
    "generate_system_prompt",
    "is_action_plan",
    "is_ast_node",
    "is_element_node",
    "is_reactive_assign",
    "json_to_openui",
    "merge_statements",
    "parse",
    "parse_message",
    "parse_response_bundle",
    "parse_structured_rules",
    "resolve_state_field",
    "serialize_ast_node",
    "strip_comments",
    "strip_fences",
    "suggest_local_patch",
    "unwrap_field_value",
    "validate_field",
    "walk_ast",
]
