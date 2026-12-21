"""Standard 82-component OpenUI Library for Streamlit (`openui_library` and `openui_prompt_options`)."""

import json
import re
from pathlib import Path
from typing import Any, Dict

from .library import Library, create_library, define_component
from .renderers import STANDARD_RENDERERS

_SPEC_PATH = Path(__file__).parent / "standard_spec.json"
_RAW_DATA: Dict[str, Any] = json.loads(_SPEC_PATH.read_text(encoding="utf-8"))
_SPEC: Dict[str, Any] = _RAW_DATA["spec"]
openui_prompt_options: Dict[str, Any] = _RAW_DATA.get("promptOptions") or {}


def _build_standard_library() -> Library:
    schema = _SPEC["schema"]
    defs = schema.get("$defs") or {}
    comp_props = schema.get("properties") or {}
    extra_defs = {k: v for k, v in defs.items() if k not in comp_props}

    components = []
    for name, meta in _SPEC["components"].items():
        sig = meta["signature"]
        bindable = set(re.findall(r"(\w+)\??: \$binding<", sig))
        props_schema = defs.get(name) or {"type": "object", "properties": {}}
        components.append(
            define_component(
                name=name,
                description=meta.get("description", ""),
                props_schema=props_schema,
                renderer=STANDARD_RENDERERS.get(name),
                bindable_props=bindable,
                signature_override=sig,
            )
        )

    lib = create_library(
        components=components,
        root=_SPEC.get("root", "Stack"),
        component_groups=_SPEC.get("componentGroups") or [],
        extra_defs=extra_defs,
        id=_SPEC.get("id"),
    )
    return lib


openui_library: Library = _build_standard_library()
