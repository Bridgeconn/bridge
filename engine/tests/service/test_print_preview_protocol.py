"""`printPreview.*` end to end (#532): a book imported as a reviewer's is, set
by the real helper, then the pages, the PDF, the options and the fonts.

The helper runs from source here (`python print_preview_main.py`); the frozen
one is exercised by `scripts/smoke_sidecars.py`."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import print_preview_service
from bridge_service import BridgeEngine
from tc_ai_bridge.language_qa_jobs import LanguageQaManager
from tc_ai_bridge.secret_store import AppSettings
from tests.support.print_preview import TORTURE, folder_digest, import_book, wait_for_preview
from tests.support.projects import call


@pytest.fixture
def project(tmp_path):
    return import_book(tmp_path / "import")


def _engine(tmp_path, path):
    engine = BridgeEngine(settings=AppSettings(path=tmp_path / "appdata" / "settings.json"))
    engine._language_qa = LanguageQaManager(debounce=0, yield_seconds=0)
    assert call(engine, "project.open", {"path": str(path)})["success"]
    return engine


def _preview(engine, **options):
    started = call(engine, "printPreview.start", options)
    assert started["success"], started
    return wait_for_preview(engine, started["result"]["jobId"])


def _a_bundled_font() -> Path:
    return print_preview_service.bundled_fonts_dir() / "NotoSerifTamil-Regular.ttf"


def test_a_preview_sets_the_open_book_and_writes_nothing_to_the_project(tmp_path, project):
    engine = _engine(tmp_path, project)
    before = folder_digest(project)
    done = _preview(engine)
    assert done["state"] == "succeeded", done
    assert done["bookId"] == "PSA" and done["chapters"] == 2 and done["verses"] == 5
    assert done["pages"] >= 2 and round(done["pageWidth"]) == 595 and round(done["pageHeight"]) == 842  # A4
    assert done["options"] == {
        "columns": 1, "paper": "a4", "font": "", "fontSize": 9.0, "hyphenation": True, "hyphenMark": "hyphen",
        "letterSpacing": False, "footnotes": True,
        "crossrefs": True, "pageNumbers": True, "verseNumbers": True, "dropCaps": True,
    }
    # English is hyphenated by the typesetter itself, which always draws a hyphen.
    assert list(done["unavailable"]) == ["hyphenMark"] and done["notices"] == []

    page = call(engine, "printPreview.page", {"jobId": done["jobId"], "page": 1})["result"]
    assert page["pages"] == done["pages"] and page["svg"].lstrip().startswith("<svg")
    # Glyph outlines, not text: the app needs no font to show a page.
    assert "<text" not in page["svg"]
    refused = call(engine, "printPreview.page", {"jobId": done["jobId"], "page": done["pages"] + 1})
    assert refused["success"] is False and "pages 1 to" in refused["error"]["message"]

    target = tmp_path / "out" / "PSA.pdf"
    saved = call(engine, "printPreview.savePdf", {"jobId": done["jobId"], "outputPath": str(target)})["result"]
    assert saved["written"] is True and saved["pages"] == done["pages"]
    assert target.read_bytes().startswith(b"%PDF-")

    # The run folder is derived data beside the settings, never the project.
    run = tmp_path / "appdata" / "print-preview"
    assert sorted(path.name for path in run.rglob("main.typ")) == ["main.typ"]
    assert TORTURE in (next(run.rglob("main.typ"))).read_text(encoding="utf-8").replace('\\"', '"')
    assert folder_digest(project) == before


def test_each_option_reaches_the_typesetter(tmp_path, project):
    engine = _engine(tmp_path, project)
    done = _preview(engine, columns=2, paper="letter", footnotes=False, crossrefs=False,
                    pageNumbers=False, verseNumbers=False, dropCaps=False, hyphenation=False, letterSpacing=True,
                    fontSize=10.5)
    assert done["state"] == "succeeded", done
    assert round(done["pageWidth"]) == 612 and round(done["pageHeight"]) == 792  # US Letter
    job = json.loads(next((tmp_path / "appdata" / "print-preview").rglob("job.json")).read_text(encoding="utf-8"))
    assert job["sysInputs"] == {
        "columns": "2", "paper": "us-letter", "lang": "en", "fonts": "Libertinus Serif", "text_size": "10.5",
        "hyphenate": "0", "tracking": "1", "footnotes": "0", "crossrefs": "0", "page_numbers": "0",
        "verse_numbers": "0", "drop_caps": "0",
    }
    # English is a language Typst hyphenates by itself.
    assert _preview(engine, hyphenation=True)["options"]["hyphenation"] is True
    job = json.loads(next((tmp_path / "appdata" / "print-preview").rglob("job.json")).read_text(encoding="utf-8"))
    assert job["sysInputs"]["hyphenate"] == "1"
    for bad in ({"columns": 3}, {"paper": "a5"}, {"footnotes": "yes"}, {"font": "A|B"}, {"hyphenMark": "dash"},
                {"fontSize": 40}, {"fontSize": "12"}, {"fontSize": True}):
        refused = call(engine, "printPreview.start", bad)
        assert refused["success"] is False and refused["error"]["code"] == "project_error", (bad, refused)


def test_words_in_an_indic_script_are_broken_by_bridges_rule_and_other_languages_say_why_not(tmp_path):
    tamil = "\\id PHP\n\\c 1\n\\p\n\\v 1 இயேசு கிறிஸ்துவின் ஊழியக்காரர்களாகிய பவுலும் தீமோத்தேயும்.\n"
    project = import_book(tmp_path / "import", tamil, file_name="50-PHP.sfm", language_id="ta", language_name="Tamil")
    engine = _engine(tmp_path, project)
    done = _preview(engine)
    assert done["state"] == "succeeded", done
    assert done["options"]["hyphenation"] is True and done["unavailable"] == {}
    run = next((tmp_path / "appdata" / "print-preview").rglob("main.typ")).parent
    # Bridge marked the syllable boundaries; the typesetter's own hyphenation is off.
    assert "ஊழி\u00adயக்\u00adகா" in (run / "main.typ").read_text(encoding="utf-8")
    assert json.loads((run / "job.json").read_text(encoding="utf-8"))["sysInputs"]["hyphenate"] == "0"
    nothing = _preview(engine, hyphenMark="none")
    assert "ஊழி\u200bயக்\u200bகா" in (run / "main.typ").read_text(encoding="utf-8")
    assert nothing["options"]["hyphenMark"] == "none"
    off = _preview(engine, hyphenation=False)
    text = (run / "main.typ").read_text(encoding="utf-8")
    assert "\u00ad" not in text and "\u200b" not in text and off["state"] == "succeeded"
    # The stored verse never holds a break mark.
    stored = call(engine, "chapter.verseData", {"chapter": "1"})["result"]["verses"]["1"]["text"]
    assert "\u00ad" not in stored and "\u200b" not in stored

    # Hindi: breaks, but no letter spacing under a head line. A language with no rule: neither.
    hindi = _engine(tmp_path / "hi", import_book(tmp_path / "hi" / "import", language_id="hi", language_name="Hindi"))
    done = _preview(hindi, letterSpacing=True)
    assert done["options"]["hyphenation"] is True and done["options"]["letterSpacing"] is False
    assert "head line" in done["unavailable"]["letterSpacing"]
    other = _engine(tmp_path / "xx", import_book(tmp_path / "xx" / "import", language_id="xyz", language_name="Other"))
    done = _preview(other)
    assert done["options"]["hyphenation"] is False and "no word-breaking rule" in done["unavailable"]["hyphenation"]


def test_the_languages_bundled_face_stands_behind_whatever_font_is_chosen(tmp_path):
    project = import_book(tmp_path / "import", language_id="ta", language_name="Tamil")
    engine = _engine(tmp_path, project)
    done = _preview(engine)
    assert done["state"] == "succeeded", done
    # The language's bundled face stands behind whatever is chosen.
    assert done["fonts"] == ["Noto Serif Tamil", "Libertinus Serif"]
    chosen = _preview(engine, font="Gentium Plus")
    assert chosen["fonts"] == ["Gentium Plus", "Noto Serif Tamil", "Libertinus Serif"]
    missing = _preview(engine, font="No Such Font Anywhere")
    assert missing["state"] == "succeeded"
    assert [note["code"] for note in missing["typesetting"]] == ["font"]


def test_a_newer_preview_replaces_the_pages_and_the_old_one_is_gone(tmp_path, project):
    engine = _engine(tmp_path, project)
    first = _preview(engine)
    second = _preview(engine, columns=2)
    assert second["jobId"] != first["jobId"]
    gone = call(engine, "printPreview.page", {"jobId": first["jobId"], "page": 1})
    assert gone["success"] is False and gone["error"]["code"] == "job_error"
    assert call(engine, "printPreview.page", {"jobId": second["jobId"], "page": 1})["success"]
    cancelled = call(engine, "printPreview.cancel", {"jobId": second["jobId"]})["result"]
    assert cancelled["state"] == "succeeded"  # nothing to cancel once it is done


def test_fonts_are_listed_in_three_groups_and_a_font_can_be_added_and_removed(tmp_path, project):
    engine = _engine(tmp_path, project)
    listed = call(engine, "printPreview.fonts")["result"]
    assert listed["automatic"] == {"family": "Libertinus Serif", "language": "en"}
    for _ in range(600):
        if not listed["loading"]:
            break
        import time

        time.sleep(0.2)
        listed = call(engine, "printPreview.fonts")["result"]
    assert listed["loading"] is False and listed["error"] == "", listed
    assert {"Noto Serif Tamil", "Gentium Plus", "Libertinus Serif"} <= set(listed["bundled"])
    assert listed["added"] == []
    assert not set(listed["system"]) & set(listed["bundled"])

    mine = tmp_path / "MyFace.ttf"
    shutil.copyfile(_a_bundled_font(), mine)
    added = call(engine, "printPreview.addFont", {"path": str(mine)})["result"]
    assert added == {"added": True, "file": "MyFace.ttf", "families": ["Noto Serif Tamil"],
                     "message": "Added Noto Serif Tamil."}
    kept = tmp_path / "appdata" / "fonts" / "MyFace.ttf"
    assert kept.read_bytes() == mine.read_bytes() and mine.exists()  # copied, not moved
    again = call(engine, "printPreview.addFont", {"path": str(mine)})["result"]
    assert again["added"] is False and "already added" in again["message"]

    other = tmp_path / "other" / "MyFace.ttf"
    other.parent.mkdir()
    shutil.copyfile(print_preview_service.bundled_fonts_dir() / "GentiumPlus-Regular.ttf", other)
    clash = call(engine, "printPreview.addFont", {"path": str(other)})
    assert clash["success"] is False and "different font file" in clash["error"]["message"]

    for name, content, reason in (
        ("notes.ttf", b"this is not a font", "not a font file Typst can read"),
        ("face.woff2", b"wOF2", "web font"),
        ("face.txt", b"x", "ends in .ttf"),
    ):
        bad = tmp_path / name
        bad.write_bytes(content)
        refused = call(engine, "printPreview.addFont", {"path": str(bad)})
        assert refused["success"] is False and reason in refused["error"]["message"], refused
    assert sorted(path.name for path in (tmp_path / "appdata" / "fonts").iterdir()) == ["MyFace.ttf"]

    for name in ("NotoSerifTamil-Regular.ttf", "../settings.json", ""):
        refused = call(engine, "printPreview.removeFont", {"file": name})
        assert refused["success"] is False, name
    assert call(engine, "printPreview.removeFont", {"file": "MyFace.ttf"})["result"] == {
        "removed": True, "file": "MyFace.ttf"}
    assert not kept.exists() and _a_bundled_font().exists()


def test_without_the_helper_a_preview_says_why(tmp_path, project, monkeypatch):
    engine = _engine(tmp_path, project)
    monkeypatch.setenv(print_preview_service.HELPER_OVERRIDE_ENV, str(tmp_path / "missing-helper"))
    refused = call(engine, "printPreview.start")
    assert refused["success"] is False and "Print preview is not available" in refused["error"]["message"]
    assert call(engine, "printPreview.status")["error"]["code"] == "job_error"


def test_no_project_no_preview(tmp_path):
    engine = BridgeEngine(settings=AppSettings(path=tmp_path / "settings.json"))
    refused = call(engine, "printPreview.start")
    assert refused["success"] is False and "No project open" in refused["error"]["message"]
