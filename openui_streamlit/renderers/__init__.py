"""Combined native Streamlit renderer registry for all 82 standard OpenUI components."""

from .charts import CHART_RENDERERS
from .content import CONTENT_RENDERERS
from .context import RenderContext
from .data_display import DATA_DISPLAY_RENDERERS
from .forms import FORM_RENDERERS
from .layout import LAYOUT_RENDERERS

STANDARD_RENDERERS = {
    **LAYOUT_RENDERERS,
    **CONTENT_RENDERERS,
    **CHART_RENDERERS,
    **FORM_RENDERERS,
    **DATA_DISPLAY_RENDERERS,
}

__all__ = ["RenderContext", "STANDARD_RENDERERS"]
