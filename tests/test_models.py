from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.models import (
    all_entries,
    custom_root,
    delete_model,
    get_entry,
    import_custom_model,
    is_complete,
    validate_custom_dir,
    MODELS,
)


def _make_fake_model(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "model.bin").write_bytes(b"\0" * 1_100_000)
    (root / "config.json").write_text("{}", encoding="utf-8")
    (root / "tokenizer.json").write_text("{}", encoding="utf-8")
    (root / "vocabulary.json").write_text("{}", encoding="utf-8")
    return root


def test_validate_custom_dir(tmp_path):
    model = _make_fake_model(tmp_path / "valid")
    assert validate_custom_dir(model) == []
    (model / "tokenizer.json").unlink()
    assert "tokenizer.json" in validate_custom_dir(model)


def test_import_list_delete_custom_model(tmp_path, monkeypatch):
    monkeypatch.setenv("KOTOBASUB_MODEL_DIR", str(tmp_path / "models"))
    source = _make_fake_model(tmp_path / "my_french_model")
    entry = import_custom_model(source, "法语", "fr")
    assert entry.id.startswith("custom:")
    assert entry.language_code == "fr"
    assert entry.is_custom
    assert entry.directory and entry.directory.is_dir()
    assert entry.directory.parent == custom_root()

    listed = {e.id: e for e in all_entries()}
    assert entry.id in listed
    assert listed[entry.id].custom_name == "法语"
    assert listed[entry.id].is_complete

    # The managed copy is deleted; the user's original folder remains.
    ok, _note = delete_model(entry.id)
    assert ok
    assert not entry.directory.exists()
    assert source.exists()
    assert entry.id not in {e.id for e in all_entries()}


def test_import_rejects_invalid_language_and_source(tmp_path, monkeypatch):
    monkeypatch.setenv("KOTOBASUB_MODEL_DIR", str(tmp_path / "models"))
    source = _make_fake_model(tmp_path / "model")
    with pytest.raises(Exception):
        import_custom_model(source, "Bad", "not-a-language")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(Exception):
        import_custom_model(empty, "Bad", "fr")


def test_delete_builtin_model_and_keep_custom(tmp_path, monkeypatch):
    monkeypatch.setenv("KOTOBASUB_MODEL_DIR", str(tmp_path / "models"))
    builtin_dir = tmp_path / "models" / "kotoba-v2.1"
    builtin_dir.mkdir(parents=True)
    (builtin_dir / "model.bin").write_bytes(b"\0" * 10)
    source = _make_fake_model(tmp_path / "custom_source")
    custom_entry = import_custom_model(source, "法语", "fr")
    ok, _note = delete_model("kotoba-v2.1")
    assert ok
    assert not builtin_dir.exists()
    # Deleting a built-in model must not affect the managed custom model.
    assert custom_entry.directory and custom_entry.directory.exists()


def test_builtin_entries_have_languages(tmp_path, monkeypatch):
    monkeypatch.setenv("KOTOBASUB_MODEL_DIR", str(tmp_path / "models"))
    entries = {e.id: e for e in all_entries()}
    assert entries["kotoba-v2.1"].language_code == "ja"
    assert entries["large-v2"].language_code == "en"
    assert entries["large-v2"].kind == "builtin"
    assert get_entry("does-not-exist").id == "kotoba-v2.1"
    assert not is_complete(MODELS["large-v2"], tmp_path / "missing")
