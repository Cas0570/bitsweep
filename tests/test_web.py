import asyncio
import base64
import json
import logging
from pathlib import Path

import pytest

from bitsweep.app import App
from bitsweep.config.settings import BROWSER_STORAGE_PREFIX
from bitsweep.web import FolderMirror, KeyValueStore, local_storage, main


class MemoryStore:
    """A ``localStorage`` stand-in that counts the writes."""

    def __init__(self) -> None:
        self.items: dict[str, str] = {}
        self.writes: list[str] = []

    def getItem(self, key: str) -> str | None:  # noqa: N802 - the browser's own method name
        return self.items.get(key)

    def setItem(self, key: str, value: str) -> None:  # noqa: N802
        self.writes.append(key)
        self.items[key] = value

    def removeItem(self, key: str) -> None:  # noqa: N802
        self.items.pop(key, None)


class FullStore(MemoryStore):
    """A store whose quota is used up."""

    def setItem(self, key: str, value: str) -> None:  # noqa: N802
        raise RuntimeError("QuotaExceededError")


def _key(name: str) -> str:
    return f"{BROWSER_STORAGE_PREFIX}file:{name}"


def _index(store: MemoryStore) -> list[str]:
    raw = store.items[f"{BROWSER_STORAGE_PREFIX}index"]
    names = json.loads(raw)
    assert isinstance(names, list)
    return names


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_a_saved_folder_comes_back_in_a_new_folder(tmp_path: Path) -> None:
    source = tmp_path / "before"
    _write(source / "settings.json", b'{"volume": 0.5}')
    _write(source / "high_score.dat", b"\x00\x01binary\xff")
    _write(source / "replays" / "one.json", b"{}")
    store = MemoryStore()
    FolderMirror(source, store).save()

    target = tmp_path / "after"
    assert FolderMirror(target, store).restore() == 3
    for name in ("settings.json", "high_score.dat", "replays/one.json"):
        assert (target / name).read_bytes() == (source / name).read_bytes()
    assert _index(store) == ["high_score.dat", "replays/one.json", "settings.json"]


def test_only_changed_files_are_written_again(tmp_path: Path) -> None:
    _write(tmp_path / "a.json", b"1")
    _write(tmp_path / "b.json", b"2")
    store = MemoryStore()
    mirror = FolderMirror(tmp_path, store)
    mirror.save()
    store.writes.clear()

    _write(tmp_path / "b.json", b"22")
    mirror.save()
    assert _key("a.json") not in store.writes
    assert _key("b.json") in store.writes
    assert base64.b64decode(store.items[_key("b.json")]) == b"22"


def test_a_deleted_file_is_forgotten(tmp_path: Path) -> None:
    _write(tmp_path / "replays" / "old.json", b"{}")
    store = MemoryStore()
    mirror = FolderMirror(tmp_path, store)
    mirror.save()
    (tmp_path / "replays" / "old.json").unlink()
    mirror.save()
    assert _key("replays/old.json") not in store.items
    assert _index(store) == []


def test_temporary_files_and_user_themes_are_left_out(tmp_path: Path) -> None:
    _write(tmp_path / "settings.json.tmp", b"half written")
    _write(tmp_path / "themes" / "mine" / "manifest.json", b"{}")
    _write(tmp_path / "settings.json", b"{}")
    store = MemoryStore()
    FolderMirror(tmp_path, store).save()
    assert _index(store) == ["settings.json"]


def test_restore_skips_paths_that_leave_the_folder_and_bad_values(tmp_path: Path) -> None:
    store = MemoryStore()
    names = ["../escape.json", "/abs.json", "", "bad.json", "good.json", 7]
    store.items[f"{BROWSER_STORAGE_PREFIX}index"] = json.dumps(names)
    for name in ("../escape.json", "/abs.json", "good.json"):
        store.items[_key(name)] = base64.b64encode(b"x").decode()
    store.items[_key("bad.json")] = "not base64!"
    folder = tmp_path / "data"
    assert FolderMirror(folder, store).restore() == 1
    assert (folder / "good.json").read_bytes() == b"x"
    assert not (tmp_path / "escape.json").exists()
    assert sorted(p.name for p in folder.iterdir()) == ["good.json"]


@pytest.mark.parametrize("index", [None, "not json", '{"a": 1}'])
def test_restore_with_no_usable_index_writes_nothing(tmp_path: Path, index: str | None) -> None:
    store = MemoryStore()
    if index is not None:
        store.items[f"{BROWSER_STORAGE_PREFIX}index"] = index
    assert FolderMirror(tmp_path / "data", store).restore() == 0
    assert not (tmp_path / "data").exists()


def test_a_full_store_is_logged_once_and_the_game_goes_on(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _write(tmp_path / "settings.json", b"{}")
    mirror = FolderMirror(tmp_path, FullStore())
    with caplog.at_level(logging.WARNING):
        mirror.save()
        mirror.save()
    assert [record.message for record in caplog.records] == [
        "Cannot keep the user data in the browser: QuotaExceededError"
    ]


def test_after_frame_saves_every_so_many_frames(tmp_path: Path) -> None:
    _write(tmp_path / "settings.json", b"{}")
    store = MemoryStore()
    mirror = FolderMirror(tmp_path, store, every=3)
    mirror.after_frame()
    mirror.after_frame()
    assert not store.items
    mirror.after_frame()
    assert _key("settings.json") in store.items


def test_there_is_no_local_storage_outside_a_browser() -> None:
    assert local_storage() is None


class _FakeApp:
    """Records how ``main`` runs the game."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.seen_at_start: list[str] = []

    async def run_in_browser(self, after_frame: object = None) -> None:
        self.seen_at_start = sorted(p.name for p in self.folder.iterdir())
        _write(self.folder / "high_score.dat", b"new")
        if callable(after_frame):
            after_frame()


def test_main_restores_the_data_before_the_game_and_saves_it_after(tmp_path: Path) -> None:
    store = MemoryStore()
    store.items[f"{BROWSER_STORAGE_PREFIX}index"] = json.dumps(["settings.json"])
    store.items[_key("settings.json")] = base64.b64encode(b"{}").decode()
    folder = tmp_path / "data"
    app = _FakeApp(folder)

    def store_factory() -> KeyValueStore:
        return store

    def app_factory() -> App:
        return app  # type: ignore[return-value]

    asyncio.run(main(store_factory, app_factory, folder))
    assert app.seen_at_start == ["settings.json"]
    assert base64.b64decode(store.items[_key("high_score.dat")]) == b"new"


def test_main_without_a_store_just_runs_the_game(tmp_path: Path) -> None:
    folder = tmp_path / "data"
    folder.mkdir()
    app = _FakeApp(folder)

    def app_factory() -> App:
        return app  # type: ignore[return-value]

    asyncio.run(main(lambda: None, app_factory, folder))
    assert (folder / "high_score.dat").read_bytes() == b"new"


def test_no_module_uses_the_ascii_codec() -> None:
    # The browser build's Python leaves the "ascii" codec out: naming it raises LookupError
    # there, so the game writes and reads its ASCII files as UTF-8 (the same bytes).
    package = Path(__file__).resolve().parents[1] / "src" / "bitsweep"
    users = [
        str(path.relative_to(package))
        for path in package.rglob("*.py")
        if any(spelling in path.read_text(encoding="utf-8") for spelling in ('"ascii"', "'ascii'"))
    ]
    assert users == []
