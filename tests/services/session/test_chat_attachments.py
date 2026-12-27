"""A PDF in chat is read with the built-in extractor: nothing on that path may need a module
that isn't part of DeepGlottt (it once did, and every PDF failed)."""

import ast
import importlib.util
import inspect

from deepglottt.services.session.turns import executor


def test_the_attachment_steps_only_import_what_ships() -> None:
    source = inspect.getsource(executor)
    names = {
        node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and node.module and "session" in node.module
    } | {"deepglottt.utils.document_extractor"}
    assert "deepglottt.services.session.attachment_parsing" not in names
    missing = [n for n in names if importlib.util.find_spec(n) is None]
    assert missing == []


def test_a_pdf_attachment_becomes_text(tmp_path) -> None:
    import base64

    import fitz

    from deepglottt.utils.document_extractor import extract_documents_from_records

    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Der Hund schläft.")
    record = {
        "id": "a",
        "type": "file",
        "filename": "lesson.pdf",
        "mime_type": "application/pdf",
        "base64": base64.b64encode(doc.tobytes()).decode(),
    }
    texts, _ = extract_documents_from_records([record])
    assert "Der Hund schläft." in "\n".join(texts)
