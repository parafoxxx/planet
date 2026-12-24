"""Making folders and files: the planner, the actions, and that nothing is overwritten."""
import itertools
import os
import subprocess
from pathlib import Path

import pytest

from app.actions import apps, control, files, registry
from app.planner import parser
from app.planner.local import local_plan


def steps(text):
    plan = local_plan(text)
    return [(s["name"], s["args"]["name"], s["args"]["where"]) for s in plan["actions"]] if plan else None


@pytest.mark.parametrize("text, expected", [
    ("make a folder on desktop and inside that make txt file",  # the request from the screenshot
     [("create_folder", "", "desktop"), ("create_file", "", "that folder")]),
    ("create a folder named Projects on desktop", [("create_folder", "Projects", "desktop")]),
    ("create a new folder called college notes in documents", [("create_folder", "college notes", "documents")]),
    ("make a folder", [("create_folder", "", "")]),
    ("new folder on desktop", [("create_folder", "", "desktop")]),
    ("desktop pe Projects naam ka folder banao aur usme ek txt file banao",
     [("create_folder", "Projects", "desktop"), ("create_file", "", "that folder")]),
    ("डेस्कटॉप पर एक फोल्डर बनाओ और उसमें एक टेक्स्ट फाइल बनाओ",
     [("create_folder", "", "डेस्कटॉप"), ("create_file", "", "that folder")]),
    ("make a folder on desktop with a text file inside", [("create_folder", "", "desktop"), ("create_file", "", "that folder")]),
    ("make folder on desktop and in that folder make a word file",
     [("create_folder", "", "desktop"), ("create_file", "", "that folder")]),
    ("create notes.txt on desktop", [("create_file", "notes.txt", "desktop")]),
    ("create a file notes dot txt in downloads", [("create_file", "notes.txt", "downloads")]),
    ("make a python file named app in the Projects folder", [("create_file", "app", "Projects")]),
    ("Projects folder mein ek txt file banao", [("create_file", "", "Projects")]),
    ("naye folder mein txt file banao", [("create_file", "", "that folder")]),
    ("D drive mein ek folder banao", [("create_folder", "", "D drive")]),
    ("make a folder on desktop and make a txt file", [("create_folder", "", "desktop"), ("create_file", "", "desktop")]),
])
def test_make_requests_are_planned_locally(text, expected):
    assert steps(text) == expected


@pytest.mark.parametrize("text", [
    "make a note to buy milk", "create a word document about AI", "make a txt file with hello world written in it",
    "create a new tab", "make a playlist", "create a folder and open it", "add a file to whatsapp",
    "make a folder for my college notes", "make a folder named Tom and Jerry", "create a reminder for 5 pm",
    "open the projects folder", "open my resume pdf", "new tab", "create an event tomorrow",
])
def test_anything_else_is_left_to_the_planner(text):
    plan = local_plan(text)
    assert not plan or all(s["name"] not in ("create_folder", "create_file") for s in plan["actions"])


def test_hundreds_of_phrasings():
    verbs = ["make", "create", "please make", "can you create", "Planet, make", "add"]
    things = ["folder", "a folder", "a new folder", "directory"]
    places = {"": "", "on desktop": "desktop", "on my desktop": "desktop", "in documents": "documents",
              "in the downloads folder": "downloads"}
    names = {"": "", "named Projects": "Projects", "called college notes": "college notes"}
    inside = ["and inside that make a txt file", "and in that folder make a word file", "with a text file in it",
              "then create a python file inside it"]
    count = 0
    for verb, thing, (place, where), (named, name) in itertools.product(verbs, things, places.items(), names.items()):
        text = " ".join(x for x in (verb, thing, named, place) if x)
        assert steps(text) == [("create_folder", name, where)], text
        for tail in inside:
            assert steps(text + " " + tail) == [("create_folder", name, where), ("create_file", "", "that folder")], text
        count += 1 + len(inside)
    assert count >= 1000


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    for key in ("desktop", "documents", "downloads"):
        (tmp_path / key).mkdir()
    monkeypatch.setattr(files, "known_folder", lambda key: tmp_path / key)
    monkeypatch.setattr(files, "recent", {"path": None, "at": 0.0})
    opened = []
    monkeypatch.setattr(os, "startfile", lambda path: opened.append(Path(path).name), raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda command, **kw: opened.append("notepad " + Path(command[1]).name))
    monkeypatch.setattr(files.time, "sleep", lambda s: None)
    return tmp_path, opened


def run(text):
    plan = local_plan(text)
    return registry.execute(plan, text), [s.get("detail") for s in plan["actions"]]


def test_the_screenshot_request_makes_the_folder_then_the_file_inside(sandbox):
    root, opened = sandbox
    status, details = run("make a folder on desktop and inside that make txt file")
    assert (root / "desktop" / "New folder" / "New Text Document.txt").is_file()
    assert details == ["Created folder “New folder” on the Desktop",
                       "Created “New Text Document.txt” in “New folder” on the Desktop · Opened it"]
    assert opened == ["New Text Document.txt"]


def test_nothing_is_overwritten(sandbox):
    root, opened = sandbox
    (root / "desktop" / "notes.txt").write_text("keep me")
    run("make a folder on desktop")
    run("make a folder on desktop")
    run("create notes.txt on desktop")
    assert (root / "desktop" / "New folder (2)").is_dir()
    assert (root / "desktop" / "notes.txt").read_text() == "keep me"
    assert (root / "desktop" / "notes (2).txt").is_file()


def test_an_existing_named_folder_is_reused(sandbox):
    root, _ = sandbox
    (root / "desktop" / "Projects").mkdir()
    status, _ = run("create a folder named Projects on desktop")
    assert status == "“Projects” is already on the Desktop · Using it"
    run("make a python file named app in it")
    assert (root / "desktop" / "Projects" / "app.py").is_file()


def test_code_files_open_in_notepad_and_never_run(sandbox):
    root, opened = sandbox
    run("make a python file named app on desktop")
    assert opened == ["notepad app.py"]


def test_office_files_come_from_the_new_menu_template(sandbox, monkeypatch, tmp_path):
    root, opened = sandbox
    template = tmp_path / "word.docx"
    template.write_bytes(b"PK template")
    monkeypatch.setattr(files, "template", lambda ext: template)
    run("make a word file named resume in documents")
    assert (root / "documents" / "resume.docx").read_bytes() == b"PK template"
    monkeypatch.setattr(files, "template", lambda ext: None)
    with pytest.raises(apps.Clarify, match="isn't installed"):
        files.create_file("budget", "excel", "documents")


def test_refusals(sandbox):
    with pytest.raises(apps.Clarify, match="not .exe"):
        files.file_type("virus.exe", "")
    with pytest.raises(apps.Clarify, match="Which folder"):
        files.location("that folder")  # nothing was made yet
    with pytest.raises(apps.Clarify, match="Windows or program folders"):
        files.location(os.environ.get("SystemRoot", r"C:\Windows"))
    assert files.safe_name("CON") == "_CON"
    assert files.safe_name("..\\..\\evil") == "evil"


def test_preview_text():
    plan = local_plan("make a folder on desktop and inside that make txt file")
    assert [parser.describe(s) for s in plan["actions"]] == [
        "New folder “New folder” on the Desktop", "New file “New Text Document.txt” inside the folder above"]


def test_the_planner_cannot_make_folders_nobody_asked_for():
    plan = {"actions": [{"name": "open_app", "args": {"name": "chrome"}},
                        {"name": "create_folder", "args": {"name": "x", "where": ""}}],
            "clarification": None, "spoken_summary": "OK"}
    assert [s["name"] for s in parser.sanitize(plan, "open chrome")["actions"]] == ["open_app"]


def test_open_file_on_a_place_opens_the_place(monkeypatch):
    job = apps.open_file({"name": "Desktop", "kind": "file"}, "")
    assert job.args == ("shell:Desktop",)


def test_open_file_asks_when_only_part_of_many_names_matched(monkeypatch):
    found = [f"C:/x/new{i}.jpg" for i in range(37)]
    monkeypatch.setattr(control, "_indexed", lambda words, folders: found)
    monkeypatch.setattr(os, "startfile", lambda p: pytest.fail("opened a guess"), raising=False)
    with pytest.raises(apps.Clarify, match="37 files"):
        control.open_file("New Folder", "file")
