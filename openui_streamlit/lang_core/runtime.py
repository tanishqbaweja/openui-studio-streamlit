"""Headless & host-agnostic OpenUI Lang 1.0 renderer runtime."""

import asyncio
import json
import re
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import unquote_plus

from .builtins import ACTION_STEPS
from .evaluator import evaluate, evaluate_root, is_action_plan, is_reactive_assign
from .parser import create_streaming_parser
from .query_manager import QueryManager, ToolProviderLike
from .store import StateStore

_PREFIX = "]]>openui:"
_MARKER_RE = re.compile(r"^\]\]>openui:([a-z]+)(?:\?(.*))?$")
_RETRY_RE = re.compile(r"([^\n])(?=\]\]>openui:content(?:\?|\r?\n|$))")
_RETRY_CUT_RE = re.compile(r"[^\n](\]\]>[a-z:]*)$")
_CONTENT_LINE_RE = re.compile(r"^\]\]>openui:content(?:\?.*)?\r?$(\n?)", re.MULTILINE)
_BARE_SCRIPTS_RE = re.compile(r"^\]\]>openui:scripts(?=\?|\r?$)", re.MULTILINE)


def unwrap_field_value(v: Any) -> Any:
    if isinstance(v, dict) and "value" in v:
        return v["value"]
    return v


def _read_attributes(query: str = "") -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not query:
        return out
    for pair in query.split("&"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            key = unquote_plus(k)
            if key:
                out[key] = unquote_plus(v)
        else:
            key = unquote_plus(pair)
            if key:
                out[key] = ""
    return out


def parse_message(raw: str, streaming: bool = False) -> Dict[str, Any]:
    if "]]>" not in raw:
        nl = raw.rfind("\n")
        last = raw[nl + 1 :]
        held = streaming and last != "" and _PREFIX.startswith(last)
        content = raw[: max(nl, 0)].rstrip("\r") if held else raw
        return {"content": content, "context": None, "attributes": {}, "end": False}

    text = _RETRY_RE.sub(r"\1\n", raw)
    if streaming:
        cut = _RETRY_CUT_RE.search(text)
        if cut and f"{_PREFIX}content".startswith(cut.group(1)):
            text = text[: cut.start() + 1]
    lines = text.split("\n")
    last = lines[-1]
    held = streaming and last != "" and (last.startswith(_PREFIX) or _PREFIX.startswith(last))
    if held:
        lines.pop()

    sections: List[Dict[str, Any]] = [{"kind": None, "attributes": {}, "lines": []}]

    def close() -> None:
        body = sections[-1]["lines"]
        if body:
            body[-1] = body[-1].rstrip("\r")

    end_at = -1
    for i, line in enumerate(lines):
        m = _MARKER_RE.match(line.rstrip("\r"))
        if not m:
            sections[-1]["lines"].append(line)
            continue
        close()
        if m.group(1) == "end":
            end_at = len(sections) - 1
            if i == len(lines) - 2 and lines[i + 1] == "":
                break
            continue
        sections.append({"kind": m.group(1), "attributes": _read_attributes(m.group(2) or ""), "lines": []})
    if held:
        close()

    kinds = [s["kind"] for s in sections]
    win = max([0] + [i for i, k in enumerate(kinds) if k == "content"])
    ctx_indices = [i for i, k in enumerate(kinds) if k == "context"]
    ctx_idx = ctx_indices[-1] if ctx_indices else -1
    context: Any = "\n".join(sections[ctx_idx]["lines"]) if ctx_idx > win else None
    if isinstance(context, str):
        try:
            context = json.loads(context)
        except Exception:
            pass
    winner = sections[win]
    return {
        "content": "\n".join(winner["lines"]),
        "context": context,
        "attributes": winner["attributes"],
        "end": end_at >= win,
    }


def parse_response_bundle(response: Optional[str], streaming: bool = False) -> Dict[str, Any]:
    text = response or ""
    line = _CONTENT_LINE_RE.search(text)
    framed = bool(line) and (not streaming or line.group(1) == "\n")
    msg = parse_message(_BARE_SCRIPTS_RE.sub(lambda m: m.group(0) + " ", text), streaming=streaming)
    program = msg["content"]
    end = msg["end"]

    if not framed and not end:
        return {"program": program, "scripts": set(), "complete": True, "isBundle": False, "error": None}
    return {
        "program": program,
        "scripts": set(),
        "complete": bool(end or not streaming or not framed),
        "isBundle": True,
        "error": None,
    }


def resolve_state_field(
    name: str,
    binding_value: Any,
    store: Optional[StateStore],
    evaluation_context: Optional[Dict[str, Any]],
    field_getter: Callable[[str], Any],
    field_setter: Callable[[str, Any], None],
) -> Dict[str, Any]:
    if is_reactive_assign(binding_value) and store is not None and evaluation_context is not None:
        target = binding_value["target"]
        expr = binding_value["expr"]

        def _set_reactive(val: Any) -> None:
            next_val = evaluate(expr, {**evaluation_context, "extraScope": {"$value": val}})
            store.set(target, next_val)

        return {"name": name, "value": store.get(target), "setValue": _set_reactive, "isReactive": True}

    existing = field_getter(name)
    return {
        "name": name,
        "value": existing if existing is not None else binding_value,
        "setValue": lambda v: field_setter(name, v),
        "isReactive": False,
    }


class RendererRuntime:
    """Host-agnostic OpenUI Lang 1.0 runtime managing parser, store, queries, mutations, and actions."""

    def __init__(
        self,
        library: Any,
        tool_provider: Optional[ToolProviderLike] = None,
        on_action: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_error: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
        on_state_update: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_parse_result: Optional[Callable[[Optional[Dict[str, Any]]], None]] = None,
        initial_state: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.library = library
        self.schema = library.to_json_schema()
        self.parser = create_streaming_parser(self.schema, getattr(library, "root", None))
        self.store = StateStore()
        self.query_manager = QueryManager(tool_provider)
        self.on_action = on_action
        self.on_error = on_error
        self.on_state_update = on_state_update
        self.on_parse_result = on_parse_result
        self.initial_state = initial_state

        self._functions = self._build_functions()
        self._actions = self.schema.get("actions")
        self._last_result: Optional[Dict[str, Any]] = None
        self._last_tree: Optional[Dict[str, Any]] = None
        self._last_program: str = ""
        self._is_streaming: bool = False
        self._bundle_blocked: bool = False
        self._runtime_errors: List[Dict[str, Any]] = []
        self._init_key: Optional[str] = None
        self._last_error_key: str = ""
        self._pending_action_tasks: set[asyncio.Task[Any]] = set()

        self.evaluation_context: Dict[str, Any] = {
            "getState": lambda name: unwrap_field_value(self.store.get(name)),
            "resolveRef": self._resolve_runtime_ref,
            "functions": self._functions,
            "actions": self._actions,
        }
        self._syncing_queries = False
        self.store.subscribe(self._on_store_change)

    def _on_store_change(self) -> None:
        if self._syncing_queries or self._is_streaming or self._bundle_blocked or self._last_result is None:
            return
        self._syncing_queries = True
        try:
            self.query_manager.evaluate_statements(
                self._last_result.get("queryStatements") or [],
                self.evaluation_context,
            )
        finally:
            self._syncing_queries = False

    def _build_functions(self) -> Dict[str, Dict[str, Any]]:
        out: Dict[str, Dict[str, Any]] = {}
        schema_fns = self.schema.get("functions") or {}
        lib_fns = getattr(self.library, "functions", None) or {}
        for name, defn in schema_fns.items():
            fn_obj = lib_fns.get(name)
            fn = getattr(fn_obj, "fn", None) if fn_obj is not None else None
            if fn is None and isinstance(defn, dict):
                fn = defn.get("fn")
            if callable(fn):
                out[name] = {**defn, "fn": fn}
        return out

    def _resolve_runtime_ref(self, name: str) -> Any:
        mut = self.query_manager.get_mutation_result(name)
        if mut is not None:
            return mut
        return self.query_manager.get_result(name)

    def get_field_value(self, form_name: Optional[str], name: str) -> Any:
        if not form_name:
            return unwrap_field_value(self.store.get(name))
        form_data = self.store.get(form_name)
        if not isinstance(form_data, dict):
            return None
        return unwrap_field_value(form_data.get(name))

    def set_field_value(
        self,
        form_name: Optional[str],
        component_type: Optional[str],
        name: str,
        value: Any,
        trigger_save: bool = True,
    ) -> None:
        wrapped = {"value": value, "componentType": component_type}
        if not form_name:
            self.store.set(name, wrapped)
        else:
            raw = self.store.get(form_name)
            form_data = dict(raw) if isinstance(raw, dict) else {}
            form_data[name] = wrapped
            self.store.set(form_name, form_data)
        if trigger_save and self.on_state_update:
            self.on_state_update(self.store.get_snapshot())

    def get_form_payload(self, form_name: Optional[str] = None) -> Dict[str, Any]:
        if form_name:
            raw = self.store.get(form_name)
            if isinstance(raw, dict):
                return {form_name: raw}
        return self.store.get_snapshot()

    def apply_default(
        self,
        name: str,
        default_value: Any,
        existing_value: Any,
        form_name: Optional[str] = None,
        component_type: Optional[str] = None,
    ) -> None:
        if not self._bundle_blocked and existing_value is None and default_value is not None:
            self.set_field_value(form_name, component_type, name, default_value, trigger_save=False)

    async def trigger_action(
        self,
        user_message: str,
        form_name: Optional[str] = None,
        action: Any = None,
    ) -> None:
        if self._bundle_blocked:
            return
        handler = self.on_action

        if isinstance(action, dict) and "steps" not in action:
            action_type = action.get("type") or "continue_conversation"
            if self._actions and action_type in self._actions:
                return
            params = dict(action.get("params") or {})
            if "url" in action:
                params["url"] = action["url"]
            if "context" in action:
                params["context"] = action["context"]
            if handler:
                handler(
                    {
                        "type": action_type,
                        "params": params,
                        "humanFriendlyMessage": user_message,
                        "formState": self.get_form_payload(form_name),
                        "formName": form_name,
                    }
                )
            return

        if is_action_plan(action):
            for step in action["steps"]:
                stype = step.get("type")
                if stype == ACTION_STEPS["Run"]:
                    if step.get("refType") == "mutation":
                        muts = (self._last_result or {}).get("mutationStatements") or []
                        mn = next((m for m in muts if m["statementId"] == step["statementId"]), None)
                        eval_args = evaluate(mn["argsAST"], self.evaluation_context) if (mn and mn.get("argsAST")) else {}
                        ok = await self.query_manager.fire_mutation(
                            step["statementId"], eval_args if isinstance(eval_args, dict) else {}
                        )
                        if not ok:
                            return
                    else:
                        self.query_manager.invalidate([step["statementId"]])
                elif stype == ACTION_STEPS["ToAssistant"]:
                    if handler:
                        params = {"context": step["context"]} if "context" in step and step["context"] is not None else {}
                        handler(
                            {
                                "type": "continue_conversation",
                                "params": params,
                                "humanFriendlyMessage": step.get("message", ""),
                                "formState": self.get_form_payload(form_name),
                                "formName": form_name,
                            }
                        )
                elif stype == ACTION_STEPS["OpenUrl"]:
                    if handler:
                        handler(
                            {
                                "type": "open_url",
                                "params": {"url": step.get("url", "")},
                                "humanFriendlyMessage": "",
                                "formState": self.get_form_payload(form_name),
                                "formName": form_name,
                            }
                        )
                elif stype == "custom_action":
                    if handler:
                        handler(
                            {
                                "type": step["name"],
                                "params": step.get("params") or {},
                                "humanFriendlyMessage": "",
                                "formState": self.get_form_payload(form_name),
                                "formName": form_name,
                            }
                        )
                elif stype == ACTION_STEPS["Set"]:
                    val_ast = step.get("valueAST")
                    if val_ast is not None:
                        val = evaluate(val_ast, self.evaluation_context)
                        self.store.set(step["target"], val)
                elif stype == ACTION_STEPS["Reset"]:
                    decls = (self._last_result or {}).get("stateDeclarations") or {}
                    for target in step.get("targets") or []:
                        self.store.set(target, decls.get(target), pristine=True)
            return

        if handler:
            handler(
                {
                    "type": "continue_conversation",
                    "params": {},
                    "humanFriendlyMessage": user_message,
                    "formState": self.get_form_payload(form_name),
                    "formName": form_name,
                }
            )

    def trigger_action_sync(
        self,
        user_message: str,
        form_name: Optional[str] = None,
        action: Any = None,
    ) -> None:
        try:
            loop = asyncio.get_running_loop()
            task = loop.create_task(self.trigger_action(user_message, form_name, action))
            self._pending_action_tasks.add(task)

            def _on_done(done_task: asyncio.Task[Any]) -> None:
                self._pending_action_tasks.discard(done_task)
                if not done_task.cancelled():
                    exc = done_task.exception()
                    if exc is not None and self.on_error is not None:
                        self.on_error([{"source": "runtime", "code": "action-error", "message": str(exc)}])

            task.add_done_callback(_on_done)
        except RuntimeError:
            asyncio.run(self.trigger_action(user_message, form_name, action))

    def update(
        self,
        response: Optional[str],
        is_streaming: bool = False,
        tool_provider: Optional[ToolProviderLike] = None,
    ) -> Dict[str, Any]:
        if tool_provider is not None:
            self.query_manager.set_provider(tool_provider)
        bundle = parse_response_bundle(response, is_streaming)
        blocked = is_streaming or not bundle["complete"] or bool(bundle["error"])
        self._is_streaming = is_streaming
        self._bundle_blocked = bundle["isBundle"] and blocked
        self._last_program = bundle["program"]

        parse_error: Optional[Dict[str, Any]] = None
        if bundle["error"]:
            parse_error = {"source": "parser", "code": "parse-failed", "message": bundle["error"]}

        result: Optional[Dict[str, Any]] = None
        if bundle["program"]:
            try:
                result = self.parser.set(bundle["program"], complete=not is_streaming)
            except Exception as exc:
                parse_error = {"source": "parser", "code": "parse-exception", "message": f"Parser crashed: {exc}"}

        self._last_result = result
        if result is not None:
            self._syncing_queries = True
            try:
                self._init_state(result.get("stateDeclarations"), self.initial_state)
            finally:
                self._syncing_queries = False

        if not (blocked if bundle["isBundle"] else is_streaming):
            if not is_streaming:
                self.query_manager.evaluate_statements(
                    (result or {}).get("queryStatements") or [],
                    self.evaluation_context,
                )
                mut_nodes = [
                    {
                        "statementId": mn["statementId"],
                        "toolName": str(evaluate(mn["toolAST"], self.evaluation_context)) if mn.get("toolAST") else "",
                    }
                    for mn in ((result or {}).get("mutationStatements") or [])
                ]
                self.query_manager.register_mutations(mut_nodes)

        return self.re_evaluate(parse_error=parse_error)

    def _init_state(
        self,
        state_decls: Optional[Dict[str, Any]],
        initial_state: Optional[Dict[str, Any]],
    ) -> None:
        if state_decls is None and initial_state is None:
            return
        key = json.dumps({"d": state_decls, "i": initial_state}, sort_keys=True, default=str)
        if key == self._init_key:
            return
        self._init_key = key
        binding_defaults: Dict[str, Any] = {}
        if initial_state:
            for k, v in initial_state.items():
                if k.startswith("$"):
                    binding_defaults[k] = v
                else:
                    self.store.set(k, v)
        self.store.initialize(state_decls or {}, binding_defaults)

    def re_evaluate(self, parse_error: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        result = self._last_result
        runtime_errors: List[Dict[str, Any]] = []
        eval_root: Optional[Dict[str, Any]] = None
        if result and (result.get("root") is not None or result.get("rootExpression") is not None):
            eval_root = evaluate_root(
                result,
                {"ctx": self.evaluation_context, "library": self.library, "store": self.store, "errors": runtime_errors},
            )
        self._runtime_errors = runtime_errors
        snap = self.query_manager.get_snapshot()
        query_errors = [e for e in snap.get("__openui_errors", []) if e.get("source") == "query"]
        self._last_tree = {
            "root": eval_root,
            "isQueryLoading": len(snap.get("__openui_loading", [])) > 0,
            "queryErrors": query_errors,
            "parseResult": result,
            "runtimeErrors": runtime_errors,
        }
        self._report_errors(parse_error, snap.get("__openui_errors", []))
        if self.on_parse_result:
            self.on_parse_result(result)
        return self._last_tree

    def _report_errors(self, parse_error: Optional[Dict[str, Any]], query_errors: List[Dict[str, Any]]) -> None:
        if not self.on_error:
            return
        if self._is_streaming:
            if self._last_error_key != "":
                self._last_error_key = ""
                self.on_error([])
            return
        errors: List[Dict[str, Any]] = []
        if parse_error:
            errors.append(parse_error)
        result = self._last_result
        if self._last_program and (not result or not result["meta"]["statementCount"]) and not parse_error:
            errors.append({"source": "parser", "code": "parse-failed", "message": "Response could not be parsed as valid openui-lang"})
        if result and result["meta"]["errors"]:
            for ve in result["meta"]["errors"]:
                errors.append({"source": "parser", **ve})
        errors.extend(self._runtime_errors)
        errors.extend(query_errors)
        key = json.dumps(errors, sort_keys=True, default=str)
        if key != self._last_error_key:
            self._last_error_key = key
            self.on_error(errors)

    async def settled(self) -> None:
        while True:
            pending = [t for t in self._pending_action_tasks if not t.done()]
            self._pending_action_tasks.intersection_update(pending)
            if not pending:
                break
            await asyncio.gather(*pending, return_exceptions=True)
        await self.query_manager.settled()
        self.re_evaluate()

    def tree(self) -> Dict[str, Any]:
        return self.re_evaluate()
