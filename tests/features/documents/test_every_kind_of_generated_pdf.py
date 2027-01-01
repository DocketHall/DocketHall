"""Every form of every PDF the app makes is tagged, and no new kind can arrive without a sample.

With PDF_SAMPLES_DIR set, the samples are also written there, for veraPDF to judge in CI.
"""

import ast
import os
from pathlib import Path

# The app first, in its own order: run alone, this file would otherwise meet a circle of imports in app.messages.webhooks.
import app.main  # noqa: F401
from tests.support.pdf_samples import SITE, BuildersRun, app_folder, every_sample
from tests.support.pdf_structure import structure_problems

# Calling one of these makes a PDF, so a function that does is a builder and needs a sample.
RENDERERS = {"render_pdf_ua", "html_to_pdf_bytes", "render_landscape_table_pdf", "typeset", "write_pdf"}
# These only pass a builder's page along.
PLUMBING = {"render_pdf_ua", "html_to_pdf_bytes", "render_landscape_table_pdf", "typeset", "_typeset"}


def builders(folder: Path) -> set[tuple[str, str]]:
    """(file, function) for every function under `folder` that makes a PDF."""
    found = set()
    for path in folder.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or node.name in PLUMBING:
                continue
            for call in ast.walk(node):
                if isinstance(call, ast.Call) and getattr(call.func, "id", getattr(call.func, "attr", "")) in RENDERERS:
                    found.add((str(path.resolve()), node.name))
    return found


def test_every_form_of_every_pdf_is_tagged(admin_client, applicant_client, anon_client, monkeypatch, tmp_path):
    import pdf_a11y_results as pdf_results
    from generate_pdf_ua_samples import generate_samples
    from validate_pdf_ua_tree import validate_pdf

    from app.pdf.verapdf import parse_verapdf_json  # noqa: F401 - loads the check before the PDF modules

    monkeypatch.setenv("APP_BASE_URL", SITE)
    out = Path(os.environ.get("PDF_SAMPLES_DIR") or tmp_path)
    run = BuildersRun(monkeypatch)
    generate_samples(out)
    for name, pdf in every_sample(admin_client, applicant_client, anon_client).items():
        assert not (out / name).exists(), f"two samples are named {name}"
        (out / name).write_bytes(pdf)

    failed = {path.name: issues for path in sorted(out.glob("*.pdf")) if (issues := validate_pdf(path, use_verapdf=False)["issues"])}
    assert failed == {}
    wrong = {path.name: problems for path in sorted(out.glob("*.pdf")) if (problems := structure_problems(path.read_bytes()))}
    assert wrong == {}
    unsampled = sorted(f"{Path(file).name}: {name}" for file, name in builders(app_folder()) - run.seen)
    assert unsampled == [], "Add a sample of what these make to tests/support/pdf_samples.py"
    kinds, _ = pdf_results.load_criteria()
    assert {pdf_results.kind_of(path.name, kinds) for path in out.glob("*.pdf")} == {kind["id"] for kind in kinds}


def test_a_new_builder_is_found(tmp_path):
    (tmp_path / "leaflets.py").write_text(
        "def leaflet_pdf(body):\n    return render_pdf_ua('Leaflet', body)\n\n"
        "def poster_pdf(html):\n    return HTML(string=html).write_pdf()\n\n"
        "def words(body):\n    return body\n", encoding="utf-8")
    assert {name for _, name in builders(tmp_path)} == {"leaflet_pdf", "poster_pdf"}
