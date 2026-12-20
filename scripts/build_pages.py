"""Build a static GitHub Pages bundle from the shared dashboard template and static assets."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
DIST_DIR = BASE_DIR / "dist"


def build_pages(output_dir: Path = DIST_DIR, api_base: str | None = None) -> Path:
    """Render templates/dashboard.html to output_dir/index.html with copied static assets."""
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(STATIC_DIR, output_dir / "static")

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
    )
    template = env.get_template("dashboard.html")

    resolved_api = (api_base if api_base is not None else os.getenv("CAP_API_BASE_URL", "")).strip()
    rendered = template.render(
        students=[],
        attendance_records=[],
        total_students=0,
        todays_count=0,
        current_status="idle",
        current_state={
            "status": "idle",
            "student": None,
            "roll_number": None,
            "room_number": None,
            "confidence": None,
            "event_id": 0,
            "updated_at": None,
        },
        models_ready=False,
        cosine_threshold=0.363,
        css_url="static/style.css",
        js_url="static/dashboard.js",
        export_url="#export-csv",
        static_demo_mode=True,
        initial_api_base=resolved_api,
    )

    (output_dir / "index.html").write_text(rendered, encoding="utf-8")
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")
    return output_dir


if __name__ == "__main__":
    out = build_pages()
    print(f"Built static GitHub Pages bundle at {out}")
