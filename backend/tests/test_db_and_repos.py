"""Tests for SQLite WAL configuration, migrations, CRUD repositories, and atomic mutations."""

from __future__ import annotations

import pytest

from app.core.models import (
    CollectionModel,
    EnvironmentModel,
    FolderModel,
    HistoryItem,
    MoveItemPayload,
    RequestModel,
    VariableItem,
)


def test_sqlite_wal_and_user_version(app_ctx) -> None:
    db, _repo, _emitter, _api = app_ctx
    with db.read() as conn:
        journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        ver = conn.execute("PRAGMA user_version;").fetchone()[0]
    assert str(journal).lower() == "wal"
    assert fk == 1
    assert ver == 1


def test_collection_folder_request_crud_duplicate_move_and_cascade(app_ctx) -> None:
    _db, repo, _emitter, _api = app_ctx
    col = repo.create_collection(CollectionModel(name="Core API"))
    f1 = repo.create_folder(FolderModel(collection_id=col.id, name="Auth"))
    f2 = repo.create_folder(FolderModel(collection_id=col.id, parent_folder_id=f1.id, name="OAuth"))
    req = repo.create_request(
        RequestModel(collection_id=col.id, folder_id=f2.id, name="Get Token", method="POST", url="https://a.test/tok")
    )

    chain = repo.get_folder_chain(f2.id)
    assert [f.name for f in chain] == ["Auth", "OAuth"]

    # Prevent moving parent folder into its descendant
    with pytest.raises(ValueError, match="descendant"):
        repo.move_item(MoveItemPayload(item_type="folder", item_id=f1.id, target_collection_id=col.id, target_folder_id=f2.id))

    # Duplicate collection clones entire nested tree
    cloned_col = repo.duplicate_collection(col.id)
    assert cloned_col.name == "Core API Copy"
    assert len(repo.list_folders(cloned_col.id)) == 2
    assert len(repo.list_requests(cloned_col.id)) == 1

    # Duplicate single request & move to root
    cloned_req = repo.duplicate_request(req.id)
    repo.move_item(MoveItemPayload(item_type="request", item_id=cloned_req.id, target_collection_id=col.id, target_folder_id=None))
    moved = repo.get_request(cloned_req.id)
    assert moved is not None and moved.folder_id is None

    # Cascade delete collection removes folders and requests
    assert repo.delete_collection(col.id) is True
    assert repo.list_folders(col.id) == []
    assert repo.list_requests(col.id) == []


def test_atomic_variable_mutations_and_history(app_ctx) -> None:
    _db, repo, _emitter, _api = app_ctx
    col = repo.create_collection(CollectionModel(name="C", variables=[VariableItem(key="k1", initial_value="a", current_value="a")]))
    env = repo.create_environment(EnvironmentModel(name="Dev", variables=[VariableItem(key="token", initial_value="old", current_value="old")]))
    repo.update_globals([VariableItem(key="g1", initial_value="v1", current_value="v1")])

    changed = repo.apply_variable_mutations(
        environment_id=env.id,
        collection_id=col.id,
        env_ops={"token": "new_tok", "added": "42"},
        col_ops={"k1": None, "k2": "b"},
        global_ops={"g1": "v2"},
    )
    assert changed == {"environment": True, "collection": True, "globals": True}

    env_after = repo.get_environment(env.id)
    assert env_after is not None
    assert {v.key: v.current_value for v in env_after.variables} == {"token": "new_tok", "added": "42"}

    col_after = repo.get_collection(col.id)
    assert col_after is not None
    assert {v.key: v.current_value for v in col_after.variables} == {"k2": "b"}

    assert {v.key: v.current_value for v in repo.get_globals()} == {"g1": "v2"}

    # History add, search, delete, clear
    h1 = repo.add_history(HistoryItem(method="GET", url="https://a/users", resolved_url="https://a/users", status_code=200))
    repo.add_history(HistoryItem(method="POST", url="https://a/orders", resolved_url="https://a/orders", status_code=201))
    assert len(repo.list_history(search="orders")) == 1
    assert repo.delete_history_item(h1.id) is True
    assert repo.clear_history() == 1
    assert repo.list_history() == []
