"""Reactive Query and Mutation manager for OpenUI Lang 1.0."""

import asyncio
import inspect
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Set, Union

from .evaluator import evaluate


class ToolNotFoundError(Exception):
    def __init__(self, tool_name: str, available_tools: Optional[List[str]] = None) -> None:
        self.tool_name = tool_name
        self.available_tools = available_tools or []
        super().__init__(f'Tool "{tool_name}" not found')


class McpToolError(Exception):
    def __init__(self, tool_name: str, tool_error_text: str) -> None:
        self.tool_name = tool_name
        self.tool_error_text = tool_error_text
        super().__init__(tool_error_text)


ToolCallable = Callable[[Dict[str, Any]], Any]
ToolProviderLike = Union[Dict[str, ToolCallable], Any]


def _stable_stringify(value: Any) -> str:
    def _norm(v: Any) -> Any:
        if isinstance(v, dict):
            return {str(k): _norm(v[k]) for k in sorted(v.keys(), key=str)}
        if isinstance(v, list):
            return [_norm(x) for x in v]
        return v

    return json.dumps(_norm(value), sort_keys=True, default=str)


def _build_cache_key(tool_name: str, args: Any, deps: Any) -> str:
    deps_key = f"::{_stable_stringify(deps)}" if deps is not None else ""
    return f"{tool_name}::{_stable_stringify(args)}{deps_key}"


@dataclass
class _QueryEntry:
    tool_name: str
    args: Any
    defaults: Any
    cache_key: str
    prev_cache_key: Optional[str] = None
    loading: bool = False
    ever_fetched: bool = False
    refresh_interval: float = 0
    needs_refetch: bool = False
    waiting: bool = False
    wait_for: Optional[List[str]] = None
    error: Optional[Dict[str, Any]] = None


@dataclass
class _CacheEntry:
    data: Any = None
    has_data: bool = False
    in_flight: bool = False
    failed: bool = False


@dataclass
class _MutationEntry:
    tool_name: str
    result: Dict[str, Any]
    error: Optional[Dict[str, Any]] = None


class QueryManager:
    def __init__(self, tool_provider: Optional[ToolProviderLike] = None) -> None:
        self._provider = tool_provider
        self._queries: Dict[str, _QueryEntry] = {}
        self._mutations: Dict[str, _MutationEntry] = {}
        self._cache: Dict[str, _CacheEntry] = {}
        self._listeners: List[Callable[[], None]] = []
        self._snapshot: Dict[str, Any] = {
            "__openui_loading": [],
            "__openui_refetching": [],
            "__openui_errors": [],
        }
        self._snapshot_json = json.dumps(self._snapshot)
        self._disposed = False
        self._generation = 0
        self._statements: List[Dict[str, Any]] = []
        self._to_node: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None
        self._nodes: Dict[str, Dict[str, Any]] = {}
        self._seen: Dict[str, Dict[str, Any]] = {}
        self._pending_tasks: Set[asyncio.Task[Any]] = set()

    def set_provider(self, tool_provider: Optional[ToolProviderLike]) -> None:
        self._provider = tool_provider

    def _call_tool_sync_or_coro(self, tool_name: str, args: Dict[str, Any]) -> Any:
        prov = self._provider
        if prov is None:
            raise ToolNotFoundError(tool_name, [])
        if isinstance(prov, dict):
            if tool_name not in prov:
                raise ToolNotFoundError(tool_name, list(prov.keys()))
            return prov[tool_name](args)
        if hasattr(prov, "call_tool"):
            return prov.call_tool(tool_name, args)
        if hasattr(prov, "callTool"):
            return prov.callTool(tool_name, args)
        raise ToolNotFoundError(tool_name, [])

    def _rebuild_snapshot(self) -> bool:
        out: Dict[str, Any] = {
            "__openui_loading": [],
            "__openui_refetching": [],
            "__openui_errors": [],
        }
        for sid, q in self._queries.items():
            out[sid] = self.get_result(sid)
            if self._is_pending(sid):
                out["__openui_loading"].append(sid)
                if q.ever_fetched:
                    out["__openui_refetching"].append(sid)
            if q.error:
                out["__openui_errors"].append(q.error)
        for sid, m in self._mutations.items():
            out[sid] = dict(m.result)
            if m.error:
                out["__openui_errors"].append(m.error)
        try:
            out_json = json.dumps(out, default=str)
            if out_json == self._snapshot_json:
                return False
            self._snapshot = out
            self._snapshot_json = out_json
        except Exception:
            self._snapshot = out
            self._snapshot_json = ""
        return True

    def _notify(self) -> None:
        for fn in list(self._listeners):
            fn()

    def _cleanup_cache_entry(self, cache_key: str) -> None:
        for q in self._queries.values():
            if q.cache_key == cache_key or q.prev_cache_key == cache_key:
                return
        self._cache.pop(cache_key, None)

    def _record_fetch_error(self, fetch_key: str, tool_name: str, err: Exception) -> None:
        if isinstance(err, ToolNotFoundError):
            failure: Dict[str, Any] = {
                "code": "tool-not-found",
                "message": f'Query tool "{tool_name}" not found',
            }
            if err.available_tools:
                failure["hint"] = f"Available tools: {', '.join(err.available_tools)}"
        elif isinstance(err, McpToolError):
            failure = {
                "code": "mcp-error",
                "message": f'Query "{tool_name}" returned an error: {err.tool_error_text}',
            }
        else:
            failure = {"code": "tool-error", "message": f'Query "{tool_name}" failed: {err}'}

        for sid, q in self._queries.items():
            if q.cache_key == fetch_key:
                q.error = {"source": "query", "statementId": sid, "component": "Query", "toolName": tool_name, **failure}
        entry = self._cache.get(fetch_key)
        if entry:
            entry.failed = True

    def _finish_fetch(self, fetch_key: str, statement_id: str, data: Any, err: Optional[Exception]) -> None:
        entry = self._cache.get(fetch_key)
        if err is None:
            if not self._disposed:
                current = self._queries.get(statement_id)
                if not current or current.cache_key != fetch_key:
                    if entry:
                        entry.in_flight = False
                    return
                if entry:
                    entry.data = data
                    entry.has_data = True
                    entry.failed = False
                current.ever_fetched = True
                for q in self._queries.values():
                    if q.cache_key == fetch_key:
                        q.error = None
                if current.prev_cache_key and current.prev_cache_key != fetch_key:
                    prev_key = current.prev_cache_key
                    current.prev_cache_key = None
                    self._cleanup_cache_entry(prev_key)
        else:
            self._record_fetch_error(fetch_key, self._queries.get(statement_id).tool_name if statement_id in self._queries else "", err)

        if entry:
            entry.in_flight = False
        current = self._queries.get(statement_id)
        if current and current.cache_key == fetch_key:
            current.loading = False
            if self._rebuild_snapshot():
                self._notify()
            if current.needs_refetch:
                current.needs_refetch = False
                self._execute_fetch(current.cache_key, statement_id)
        else:
            if self._rebuild_snapshot():
                self._notify()
        self._reevaluate_readers()

    def _execute_fetch(self, cache_key: str, statement_id: str) -> None:
        if self._provider is None:
            return
        q = self._queries.get(statement_id)
        if not q:
            return
        fetch_key = cache_key
        tool_name = q.tool_name
        args = q.args if isinstance(q.args, dict) else {}

        entry = self._cache.get(fetch_key)
        if entry is None:
            entry = _CacheEntry(in_flight=True)
            self._cache[fetch_key] = entry
        else:
            entry.in_flight = True
        q.loading = True
        self._rebuild_snapshot()
        self._notify()

        try:
            res = self._call_tool_sync_or_coro(tool_name, args)
            if inspect.isawaitable(res):
                try:
                    loop = asyncio.get_running_loop()
                    async def _run_async() -> None:
                        finished = False
                        try:
                            awaited = await res
                            finished = True
                            self._finish_fetch(fetch_key, statement_id, awaited, None)
                        except Exception as exc:
                            finished = True
                            self._finish_fetch(fetch_key, statement_id, None, exc)
                        finally:
                            if not finished:
                                entry_obj = self._cache.get(fetch_key)
                                if entry_obj:
                                    entry_obj.in_flight = False
                                current = self._queries.get(statement_id)
                                if current and current.cache_key == fetch_key:
                                    current.loading = False
                            task = asyncio.current_task()
                            if task is not None:
                                self._pending_tasks.discard(task)
                    task = loop.create_task(_run_async())
                    self._pending_tasks.add(task)
                    return
                except RuntimeError:
                    res = asyncio.run(res)  # synchronous host fallback
            self._finish_fetch(fetch_key, statement_id, res, None)
        except Exception as exc:
            self._finish_fetch(fetch_key, statement_id, None, exc)

    def _to_query_node(
        self,
        stmt: Dict[str, Any],
        context: Dict[str, Any],
        extra_deps: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None,
    ) -> Dict[str, Any]:
        tool_name = str(evaluate(stmt["toolAST"], context)) if stmt.get("toolAST") else ""
        deps: Dict[str, Any] = {}
        for ref in stmt.get("deps") or []:
            deps[ref] = context["getState"](ref)
        if extra_deps:
            ed = extra_deps(tool_name)
            if ed:
                deps.update(ed)
        return {
            "statementId": stmt["statementId"],
            "toolName": tool_name,
            "args": evaluate(stmt["argsAST"], context) if stmt.get("argsAST") else None,
            "defaults": evaluate(stmt["defaultsAST"], context) if stmt.get("defaultsAST") else None,
            "refreshInterval": evaluate(stmt["refreshAST"], context) if stmt.get("refreshAST") else None,
            "deps": deps if deps else None,
            "complete": stmt.get("complete", True),
            "waitFor": stmt.get("waitFor"),
        }

    def _build_node(self, stmt: Dict[str, Any]) -> Dict[str, Any]:
        reads: Dict[str, Any] = {}
        for wid in stmt.get("waitFor") or []:
            has_d, val = self._get_data(wid)
            reads[wid] = val if has_d else None
        assert self._to_node is not None
        node = self._to_node(stmt)
        self._seen[stmt["statementId"]] = reads
        self._nodes[stmt["statementId"]] = node
        return node

    def evaluate_statements(
        self,
        statements: List[Dict[str, Any]],
        context: Dict[str, Any],
        extra_deps: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None,
    ) -> None:
        if self._disposed:
            return
        self._statements = statements
        self._to_node = lambda s: self._to_query_node(s, context, extra_deps)
        self._nodes.clear()
        self._seen.clear()
        self.evaluate_queries([self._build_node(s) for s in statements], reset_meta=False)
        self._reevaluate_readers()

    def _reevaluate_readers(self) -> None:
        for _ in range(len(self._statements) + 1):
            if self._disposed or not self._to_node:
                return
            stale: Set[str] = set()
            for s in self._statements:
                sid = s["statementId"]
                prev_reads = self._seen.get(sid, {})
                for wid in s.get("waitFor") or []:
                    has_d, val = self._get_data(wid)
                    cur_v = val if has_d else None
                    if wid not in prev_reads or prev_reads[wid] != cur_v:
                        stale.add(sid)
                        break
            if not stale:
                return
            nodes = [self._build_node(s) if s["statementId"] in stale else self._nodes[s["statementId"]] for s in self._statements]
            self.evaluate_queries(nodes, reset_meta=False)

    def evaluate_queries(self, query_nodes: List[Dict[str, Any]], reset_meta: bool = True) -> None:
        if self._disposed:
            return
        if reset_meta:
            self._statements = []
            self._to_node = None
            self._nodes.clear()
            self._seen.clear()

        active_ids = {n["statementId"] for n in query_nodes}
        for sid in list(self._queries.keys()):
            if sid not in active_ids:
                q = self._queries.pop(sid)
                self._cleanup_cache_entry(q.cache_key)
                if q.prev_cache_key:
                    self._cleanup_cache_entry(q.prev_cache_key)

        for node in query_nodes:
            if not node.get("complete", True):
                continue
            sid = node["statementId"]
            cache_key = _build_cache_key(node["toolName"], node["args"], node.get("deps"))
            existing = self._queries.get(sid)
            if existing is not None:
                if existing.cache_key != cache_key:
                    old_key = existing.cache_key
                    old_entry = self._cache.get(old_key)
                    dropped_prev: Optional[str] = None
                    if old_entry and old_entry.has_data:
                        if existing.prev_cache_key and existing.prev_cache_key != old_key:
                            dropped_prev = existing.prev_cache_key
                        existing.prev_cache_key = old_key
                    else:
                        dropped_prev = old_key
                    existing.cache_key = cache_key
                    if existing.prev_cache_key == cache_key:
                        existing.prev_cache_key = None
                    existing.error = None
                    if dropped_prev and dropped_prev != cache_key:
                        self._cleanup_cache_entry(dropped_prev)
                existing.tool_name = node["toolName"]
                existing.args = node["args"]
                existing.defaults = node["defaults"]
            else:
                self._queries[sid] = _QueryEntry(
                    tool_name=node["toolName"],
                    args=node["args"],
                    defaults=node["defaults"],
                    cache_key=cache_key,
                )

            q = self._queries[sid]
            q.wait_for = node.get("waitFor")
            q.waiting = any(not self._get_data(dep)[0] for dep in (q.wait_for or []))
            if q.waiting:
                continue

            entry = self._cache.get(cache_key)
            settled = entry is not None and (entry.has_data or entry.failed)
            if self._provider is not None and not settled and not (entry and entry.in_flight):
                self._execute_fetch(cache_key, sid)

        if self._rebuild_snapshot():
            self._notify()

    def _get_data(self, statement_id: str) -> tuple[bool, Any]:
        q = self._queries.get(statement_id)
        if not q:
            return False, None
        entry = self._cache.get(q.cache_key)
        if entry and entry.has_data:
            return True, entry.data
        if q.prev_cache_key:
            prev = self._cache.get(q.prev_cache_key)
            if prev and prev.has_data:
                return True, prev.data
        return False, None

    def _is_pending(self, statement_id: str, seen: Optional[Set[str]] = None) -> bool:
        if seen is None:
            seen = set()
        q = self._queries.get(statement_id)
        if not q or statement_id in seen:
            return False
        seen.add(statement_id)
        if q.loading:
            return True
        if q.waiting and q.wait_for:
            return any(self._is_pending(dep, seen) for dep in q.wait_for)
        return False

    def get_result(self, statement_id: str) -> Any:
        q = self._queries.get(statement_id)
        if not q:
            return None
        has_d, data = self._get_data(statement_id)
        return data if has_d else q.defaults

    def is_loading(self, statement_id: str) -> bool:
        return self._is_pending(statement_id)

    def invalidate(self, statement_ids: Optional[List[str]] = None) -> None:
        if self._disposed or self._provider is None:
            return
        targets = [sid for sid in statement_ids if sid in self._queries] if statement_ids else list(self._queries.keys())
        for sid in targets:
            q = self._queries.get(sid)
            if not q or q.waiting:
                continue
            entry = self._cache.get(q.cache_key)
            if entry and entry.in_flight:
                q.needs_refetch = True
            else:
                self._execute_fetch(q.cache_key, sid)

    def register_mutations(self, nodes: List[Dict[str, str]]) -> None:
        active = {n["statementId"] for n in nodes}
        for sid in list(self._mutations.keys()):
            if sid not in active:
                self._mutations.pop(sid)
        for node in nodes:
            sid = node["statementId"]
            existing = self._mutations.get(sid)
            if existing:
                if existing.tool_name != node["toolName"]:
                    existing.tool_name = node["toolName"]
                    existing.result = {"status": "idle", "data": None, "error": None}
                    existing.error = None
            else:
                self._mutations[sid] = _MutationEntry(tool_name=node["toolName"], result={"status": "idle"})
        if self._rebuild_snapshot():
            self._notify()

    async def fire_mutation(
        self,
        statement_id: str,
        evaluated_args: Dict[str, Any],
        refresh_query_ids: Optional[List[str]] = None,
    ) -> bool:
        if self._disposed or self._provider is None:
            return False
        m = self._mutations.get(statement_id)
        if not m or m.result.get("status") == "loading":
            return False
        gen = self._generation
        m.result = {"status": "loading"}
        self._rebuild_snapshot()
        self._notify()

        success = False
        try:
            res = self._call_tool_sync_or_coro(m.tool_name, evaluated_args)
            if inspect.isawaitable(res):
                res = await res
            if self._disposed or gen != self._generation:
                return False
            m.result = {"status": "success", "data": res}
            m.error = None
            success = True
        except Exception as err:
            if self._disposed or gen != self._generation:
                return False
            msg = str(err)
            m.result = {"status": "error", "error": msg}
            if isinstance(err, ToolNotFoundError):
                m.error = {
                    "source": "mutation",
                    "code": "tool-not-found",
                    "message": f'Mutation tool "{m.tool_name}" not found',
                    "statementId": statement_id,
                    "component": "Mutation",
                    "toolName": m.tool_name,
                    **({"hint": f"Available tools: {', '.join(err.available_tools)}"} if err.available_tools else {}),
                }
            elif isinstance(err, McpToolError):
                m.error = {
                    "source": "mutation",
                    "code": "mcp-error",
                    "message": f'Mutation "{m.tool_name}" returned an error: {err.tool_error_text}',
                    "statementId": statement_id,
                    "component": "Mutation",
                    "toolName": m.tool_name,
                }
            else:
                m.error = {
                    "source": "mutation",
                    "code": "tool-error",
                    "message": f'Mutation "{m.tool_name}" failed: {msg}',
                    "statementId": statement_id,
                    "component": "Mutation",
                    "toolName": m.tool_name,
                }

        self._rebuild_snapshot()
        self._notify()
        if success and refresh_query_ids:
            self.invalidate(refresh_query_ids)
        return success

    def fire_mutation_sync(
        self,
        statement_id: str,
        evaluated_args: Dict[str, Any],
        refresh_query_ids: Optional[List[str]] = None,
    ) -> bool:
        try:
            loop = asyncio.get_running_loop()
            task = loop.create_task(self.fire_mutation(statement_id, evaluated_args, refresh_query_ids))
            self._pending_tasks.add(task)
            task.add_done_callback(lambda t: self._pending_tasks.discard(t))
            return True
        except RuntimeError:
            return asyncio.run(self.fire_mutation(statement_id, evaluated_args, refresh_query_ids))

    def get_mutation_result(self, statement_id: str) -> Optional[Dict[str, Any]]:
        m = self._mutations.get(statement_id)
        return dict(m.result) if m else None

    def subscribe(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _unsub() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _unsub

    def get_snapshot(self) -> Dict[str, Any]:
        return dict(self._snapshot)

    async def settled(self) -> None:
        while True:
            pending = [t for t in self._pending_tasks if not t.done()]
            self._pending_tasks.intersection_update(pending)
            if not pending:
                break
            await asyncio.gather(*pending, return_exceptions=True)

    def activate(self) -> None:
        self._disposed = False

    def dispose(self) -> None:
        self._disposed = True
        self._generation += 1
        self._listeners.clear()
        for q in self._queries.values():
            q.refresh_interval = 0
            q.loading = False
            q.needs_refetch = False
        self._mutations.clear()
