"""The emitter's output through Typst (#532): the helper compiles a whole
real book under every value of every option, and text that Typst markup would
choke on prints. One helper process per compile, from source."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import print_preview_main
import print_preview_service
from tc_ai_bridge.print_typst import BookSource, ChapterSource, emit_book
from tests.support.paths import ENGINE_ROOT
from tests.support.print_preview import TORTURE, book_source_from_usfm

HELPER = ENGINE_ROOT / "print_preview_main.py"
BASE = {"columns": "1", "paper": "a4", "lang": "ta", "fonts": "Noto Serif Tamil|Libertinus Serif",
        "hyphenate": "0", "footnotes": "1", "crossrefs": "1", "page_numbers": "1",
        "verse_numbers": "1", "drop_caps": "1"}


def _compile(folder: Path, source: str, inputs: dict[str, str]) -> dict:
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(print_preview_service.templates_root(), folder / "templates")
    (folder / "main.typ").write_text(source, encoding="utf-8")
    job = {
        "mode": "compile", "main": str(folder / "main.typ"), "root": str(folder),
        "fontPaths": [str(print_preview_service.bundled_fonts_dir())], "ignoreSystemFonts": True,
        "sysInputs": inputs, "packageCachePath": str(folder / "package-cache"),
        "pagesDir": str(folder / "pages"), "pdf": str(folder / "preview.pdf"),
        "result": str(folder / "result.json"),
    }
    (folder / "job.json").write_text(json.dumps(job), encoding="utf-8")
    done = subprocess.run([sys.executable, str(HELPER), str(folder / "job.json")], capture_output=True, timeout=300)
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    assert done.returncode == (0 if result["ok"] else 1)
    # The answer on stdout is the answer in the file, and nothing else is printed.
    assert json.loads(done.stdout.decode("utf-8")) == result
    return result


@pytest.fixture(scope="module")
def philippians(tamil_php_usfm):
    return emit_book(book_source_from_usfm(tamil_php_usfm)).source


@pytest.mark.parametrize("change", [
    {}, {"columns": "2"}, {"paper": "us-letter"}, {"footnotes": "0"}, {"crossrefs": "0"},
    {"page_numbers": "0"}, {"verse_numbers": "0"}, {"drop_caps": "0"}, {"hyphenate": "1", "lang": "en"},
    {"columns": "2", "paper": "us-letter", "footnotes": "0", "crossrefs": "0", "page_numbers": "0",
     "verse_numbers": "0", "drop_caps": "0"},
], ids=lambda change: ",".join(f"{key}={value}" for key, value in change.items()) or "defaults")
def test_philippians_compiles_under_every_option(tmp_path, philippians, change):
    result = _compile(tmp_path / "run", philippians, {**BASE, **change})
    assert result["ok"], result
    assert result["pages"] >= 4
    width, height = round(result["pageWidth"]), round(result["pageHeight"])
    assert (width, height) == ((612, 792) if change.get("paper") == "us-letter" else (595, 842))
    pages = sorted((tmp_path / "run" / "pages").glob("page-*.svg"))
    assert len(pages) == result["pages"] and pages[0].name == "page-0001.svg"
    assert (tmp_path / "run" / "preview.pdf").read_bytes().startswith(b"%PDF-")
    # No font had to be looked for: the bundled face is named and found.
    assert not [w for w in result["warnings"] if "unknown font family" in w["message"]]


def test_the_text_size_scales_the_page_and_nine_points_is_the_styles_own(tmp_path, philippians):
    pages = {
        size: _compile(tmp_path / f"run-{size}", philippians, {**BASE, "text_size": size})["pages"]
        for size in ("7", "9", "12.5")
    }
    assert pages["7"] < pages["9"] < pages["12.5"], pages
    assert _compile(tmp_path / "plain", philippians, BASE)["pages"] == pages["9"]


def test_text_typst_markup_would_break_on_prints(tmp_path):
    book = emit_book(BookSource(
        book_id="GEN", headers=({"tag": "mt", "content": "Genesis"},),
        chapters=(ChapterSource(number="1", verses=(("1", TORTURE), ("2", "] and [ and #panic(\"no\")")),
                                openers={"1": "p"}),),
    ))
    result = _compile(tmp_path / "run", book.source, {**BASE, "lang": "en", "fonts": "Libertinus Serif"})
    assert result["ok"], result
    # The same words as Typst markup do not compile: this is what the string
    # literals are for.
    raw = book.source.split("#chapter(", 1)[0] + f"#p[{TORTURE}]\n"
    refused = _compile(tmp_path / "raw", raw, {**BASE, "lang": "en", "fonts": "Libertinus Serif"})
    assert refused["ok"] is False and refused["error"]


def test_a_document_that_does_not_compile_answers_with_the_reason(tmp_path):
    result = _compile(tmp_path / "run", '#import "templates/bridge_layout.typ": *\n#no_such_function[]\n', BASE)
    assert result == {"ok": False, "error": "unknown variable: no_such_function",
                      "diagnostic": result["diagnostic"], "hints": result["hints"]}
    assert not list((tmp_path / "run" / "pages").glob("*.svg"))


def test_the_helper_lists_fonts_and_reads_no_web_font(tmp_path):
    result = print_preview_main.run({
        "mode": "fonts", "fontPaths": [str(print_preview_service.bundled_fonts_dir())],
        "includeSystemFonts": False, "includeEmbeddedFonts": False,
    })
    tamil = [font for font in result["fonts"] if font["family"] == "Noto Serif Tamil"]
    assert sorted(font["weight"] for font in tamil) == [400, 700]
    assert all(Path(font["path"]).suffix == ".ttf" for font in result["fonts"])
    web = tmp_path / "web"
    web.mkdir()
    shutil.copyfile(ENGINE_ROOT.parent / "public" / "fonts" / "NotoSerifTamil-Regular.woff2",
                    web / "NotoSerifTamil-Regular.woff2")
    assert print_preview_main.run({"mode": "fonts", "fontPaths": [str(web)], "includeSystemFonts": False,
                                   "includeEmbeddedFonts": False})["fonts"] == []


def test_the_helper_refuses_what_it_was_not_asked_for(tmp_path, capsys):
    assert print_preview_main.main([]) == 2
    assert print_preview_main.main(["--version"]) == 0
    assert capsys.readouterr().out.startswith("bridge-print-preview typst-py ")
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"mode": "other", "result": str(tmp_path / "result.json")}), encoding="utf-8")
    assert print_preview_main.main([str(job)]) == 1
    assert json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))["ok"] is False
