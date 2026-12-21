"""Component Library builder (`define_component`, `create_library`, `Library.extend`) for OpenUI Streamlit."""

import copy
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

from .lang_core.prompt import _json_schema_type_str
from .lang_core.validation import get_type_from_schema

RendererFn = Callable[[Dict[str, Any], Any], Any]


@dataclass
class ComponentDef:
    name: str
    description: str
    props_schema: Dict[str, Any]
    renderer: Optional[RendererFn] = None
    bindable_props: Set[str] = field(default_factory=set)
    signature_override: Optional[str] = None

    def signature(self) -> str:
        if self.signature_override:
            return self.signature_override
        props = self.props_schema.get("properties") or {}
        req = set(self.props_schema.get("required") or [])
        parts: List[str] = []
        for pname, pschema in props.items():
            opt = "" if pname in req else "?"
            if pname in self.bindable_props:
                inner = get_type_from_schema(pschema) or "any"
                tstr = f"$binding<{inner}>"
            else:
                tstr = _format_prop_type(pschema)
            parts.append(f"{pname}{opt}: {tstr}")
        return f"{self.name}({', '.join(parts)})"


def _format_prop_type(schema: Any) -> str:
    if not isinstance(schema, dict):
        return "any"
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    for union_key in ("anyOf", "oneOf"):
        if isinstance(schema.get(union_key), list):
            return " | ".join(_format_prop_type(sub) for sub in schema[union_key])
    if schema.get("type") == "array":
        items = schema.get("items")
        if isinstance(items, dict):
            return f"{_format_prop_type(items)}[]"
        return "any[]"
    return _json_schema_type_str(schema)


@dataclass
class FunctionDef:
    name: str
    description: str
    params_schema: Dict[str, Any]
    fn: Callable[[Dict[str, Any]], Any]
    returns_schema: Optional[Dict[str, Any]] = None

    def signature(self) -> str:
        props = self.params_schema.get("properties") or {}
        req = set(self.params_schema.get("required") or [])
        parts = [f"{k}{'' if k in req else '?'}: {_format_prop_type(v)}" for k, v in props.items()]
        ret = f" -> {_format_prop_type(self.returns_schema)}" if self.returns_schema else ""
        return f"{self.name}({', '.join(parts)}){ret}"


@dataclass
class ActionDef:
    name: str
    description: str
    params_schema: Dict[str, Any]

    def signature(self) -> str:
        props = self.params_schema.get("properties") or {}
        req = set(self.params_schema.get("required") or [])
        parts = [f"{k}{'' if k in req else '?'}: {_format_prop_type(v)}" for k, v in props.items()]
        return f"{self.name}({', '.join(parts)})"


def define_component(
    name: str,
    props_schema: Dict[str, Any],
    renderer: Optional[RendererFn] = None,
    description: str = "",
    bindable_props: Optional[Set[str]] = None,
    signature_override: Optional[str] = None,
) -> ComponentDef:
    return ComponentDef(
        name=name,
        description=description,
        props_schema=props_schema,
        renderer=renderer,
        bindable_props=set(bindable_props or ()),
        signature_override=signature_override,
    )


def define_function(
    name: str,
    params_schema: Dict[str, Any],
    fn: Callable[[Dict[str, Any]], Any],
    description: str = "",
    returns_schema: Optional[Dict[str, Any]] = None,
) -> FunctionDef:
    return FunctionDef(
        name=name,
        description=description,
        params_schema=params_schema,
        fn=fn,
        returns_schema=returns_schema,
    )


def define_action(
    name: str,
    params_schema: Dict[str, Any],
    description: str = "",
) -> ActionDef:
    return ActionDef(name=name, description=description, params_schema=params_schema)


class Library:
    def __init__(
        self,
        components: List[ComponentDef],
        root: Optional[str] = None,
        component_groups: Optional[List[Dict[str, Any]]] = None,
        functions: Optional[List[FunctionDef]] = None,
        actions: Optional[List[ActionDef]] = None,
        extra_defs: Optional[Dict[str, Any]] = None,
        id: Optional[str] = None,
    ) -> None:
        self.id = id
        self.root = root
        self.components: Dict[str, ComponentDef] = {c.name: c for c in components}
        self.component_groups: List[Dict[str, Any]] = copy.deepcopy(component_groups or [])
        self.functions: Dict[str, FunctionDef] = {f.name: f for f in (functions or [])}
        self.actions: Dict[str, ActionDef] = {a.name: a for a in (actions or [])}
        self.extra_defs: Dict[str, Any] = copy.deepcopy(extra_defs or {})

    def is_reactive_prop(self, component_name: str, prop_name: str) -> bool:
        comp = self.components.get(component_name)
        return bool(comp and prop_name in comp.bindable_props)

    def to_json_schema(self) -> Dict[str, Any]:
        defs: Dict[str, Any] = copy.deepcopy(self.extra_defs)
        if "ActionExpression" not in defs:
            defs["ActionExpression"] = {
                "anyOf": [
                    {
                        "type": "object",
                        "properties": {"type": {"const": "open_url"}, "url": {"type": "string"}},
                        "required": ["type", "url"],
                    },
                    {
                        "type": "object",
                        "properties": {"type": {"const": "continue_conversation"}, "context": {"type": "string"}},
                        "required": ["type"],
                    },
                    {
                        "type": "object",
                        "properties": {"type": {"type": "string"}, "params": {"type": "object"}},
                        "required": ["type"],
                    },
                ]
            }
        properties: Dict[str, Any] = {}
        for name, comp in self.components.items():
            properties[name] = {"$ref": f"#/$defs/{name}"}
            defs[name] = copy.deepcopy(comp.props_schema)
        out: Dict[str, Any] = {"properties": properties, "$defs": defs}
        if self.functions:
            out["functions"] = {
                fn.name: {
                    "description": fn.description,
                    "params": copy.deepcopy(fn.params_schema),
                    **({"returns": copy.deepcopy(fn.returns_schema)} if fn.returns_schema else {}),
                }
                for fn in self.functions.values()
            }
        if self.actions:
            out["actions"] = {
                act.name: {
                    "description": act.description,
                    "params": copy.deepcopy(act.params_schema),
                }
                for act in self.actions.values()
            }
        return out

    def to_spec(self) -> Dict[str, Any]:
        spec: Dict[str, Any] = {
            **({"id": self.id} if self.id else {}),
            **({"root": self.root} if self.root else {}),
            "schema": self.to_json_schema(),
            "components": {
                name: {"signature": comp.signature(), "description": comp.description}
                for name, comp in self.components.items()
            },
            **({"componentGroups": self.component_groups} if self.component_groups else {}),
        }
        if self.functions:
            spec["functions"] = {
                fn.name: {"signature": fn.signature(), "description": fn.description}
                for fn in self.functions.values()
            }
        if self.actions:
            spec["actions"] = {
                act.name: {"signature": act.signature(), "description": act.description}
                for act in self.actions.values()
            }
        return spec

    def extend(
        self,
        add: Optional[List[ComponentDef]] = None,
        override: Optional[List[ComponentDef]] = None,
        remove: Optional[List[str]] = None,
        functions: Optional[List[FunctionDef]] = None,
        actions: Optional[List[ActionDef]] = None,
        root: Optional[str] = None,
    ) -> "Library":
        comps = dict(self.components)
        for name in remove or []:
            comps.pop(name, None)
        for comp in override or []:
            comps[comp.name] = comp
        for comp in add or []:
            if comp.name in comps:
                raise ValueError(f'Component "{comp.name}" already exists in library')
            comps[comp.name] = comp
        fns = dict(self.functions)
        for fn in functions or []:
            fns[fn.name] = fn
        acts = dict(self.actions)
        for act in actions or []:
            acts[act.name] = act
        removed_set = set(remove or [])
        groups = self.component_groups
        if removed_set and groups:
            pruned: List[Dict[str, Any]] = []
            for grp in copy.deepcopy(groups):
                if isinstance(grp, dict) and isinstance(grp.get("components"), list):
                    grp["components"] = [c for c in grp["components"] if c not in removed_set]
                    if grp["components"]:
                        pruned.append(grp)
                else:
                    pruned.append(grp)
            groups = pruned
        return Library(
            components=list(comps.values()),
            root=root or self.root,
            component_groups=groups,
            functions=list(fns.values()),
            actions=list(acts.values()),
            extra_defs=self.extra_defs,
            id=self.id,
        )


def create_library(
    components: List[ComponentDef],
    root: Optional[str] = None,
    component_groups: Optional[List[Dict[str, Any]]] = None,
    functions: Optional[List[FunctionDef]] = None,
    actions: Optional[List[ActionDef]] = None,
    extra_defs: Optional[Dict[str, Any]] = None,
    id: Optional[str] = None,
) -> Library:
    return Library(
        components=components,
        root=root,
        component_groups=component_groups,
        functions=functions,
        actions=actions,
        extra_defs=extra_defs,
        id=id,
    )
