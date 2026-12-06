"""High-efficiency variable resolution engine with Postman precedence & dynamic vars."""

from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional
from uuid import uuid4

from app.core.models import VariableItem

# Precompiled regex for {{variable}} tokens (zero per-call compilation cost).
VAR_PATTERN = re.compile(r"\{\{\s*([^{}\s]+)\s*\}\}")

_MAX_RECURSION_DEPTH = 10

_FIRST_NAMES = ("alex", "sam", "jordan", "taylor", "morgan", "casey", "riley", "quinn", "avery", "devon")
_DOMAINS = ("example.com", "test.local", "reqforge.dev", "mail.test")


def _dynamic_guid() -> str:
    return str(uuid4())


def _dynamic_timestamp() -> str:
    return str(int(time.time()))


def _dynamic_iso_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _dynamic_random_int() -> str:
    return str(random.randint(0, 1000))


def _dynamic_random_email() -> str:
    name = random.choice(_FIRST_NAMES)
    num = random.randint(10, 9999)
    domain = random.choice(_DOMAINS)
    return f"{name}{num}@{domain}"


DYNAMIC_GENERATORS: dict[str, Callable[[], str]] = {
    "$guid": _dynamic_guid,
    "$randomUUID": _dynamic_guid,
    "$timestamp": _dynamic_timestamp,
    "$isoTimestamp": _dynamic_iso_timestamp,
    "$randomInt": _dynamic_random_int,
    "$randomEmail": _dynamic_random_email,
}


@dataclass
class VariableScopes:
    """Mutable scoped variable context respecting exact Postman precedence.

    Precedence (highest -> lowest):
        Local (ephemeral) > Environment > Folder (leaf -> root) > Collection > Global > Dynamic ($...)
    """

    local_vars: dict[str, str] = field(default_factory=dict)
    env_vars: dict[str, str] = field(default_factory=dict)
    folder_vars: dict[str, str] = field(default_factory=dict)
    collection_vars: dict[str, str] = field(default_factory=dict)
    global_vars: dict[str, str] = field(default_factory=dict)
    secret_keys: set[str] = field(default_factory=set)

    # Track explicit script mutations (key -> new_val, or None for unset)
    env_mutations: dict[str, Optional[str]] = field(default_factory=dict)
    collection_mutations: dict[str, Optional[str]] = field(default_factory=dict)
    global_mutations: dict[str, Optional[str]] = field(default_factory=dict)

    @classmethod
    def from_models(
        cls,
        *,
        globals_list: list[VariableItem] | None = None,
        collection_list: list[VariableItem] | None = None,
        folder_lists: list[list[VariableItem]] | None = None,
        env_list: list[VariableItem] | None = None,
        local_vars: dict[str, str] | None = None,
    ) -> "VariableScopes":
        secrets: set[str] = set()

        def _extract(items: list[VariableItem] | None) -> dict[str, str]:
            out: dict[str, str] = {}
            if not items:
                return out
            for item in items:
                if item.enabled and item.key:
                    out[item.key] = item.effective_value
                    if item.type == "secret":
                        secrets.add(item.key)
            return out

        merged_folders: dict[str, str] = {}
        # folder_lists is top-down (root -> leaf), so leaf overwrites parent.
        for fl in folder_lists or []:
            merged_folders.update(_extract(fl))

        return cls(
            local_vars=dict(local_vars or {}),
            env_vars=_extract(env_list),
            folder_vars=merged_folders,
            collection_vars=_extract(collection_list),
            global_vars=_extract(globals_list),
            secret_keys=secrets,
        )

    def lookup_with_scope(self, key: str) -> tuple[Optional[str], str]:
        if key in self.local_vars:
            return self.local_vars[key], "local"
        if key in self.env_vars:
            return self.env_vars[key], "environment"
        if key in self.folder_vars:
            return self.folder_vars[key], "collection"
        if key in self.collection_vars:
            return self.collection_vars[key], "collection"
        if key in self.global_vars:
            return self.global_vars[key], "global"
        gen = DYNAMIC_GENERATORS.get(key)
        if gen is not None:
            return gen(), "dynamic"
        return None, "unresolved"

    def get(self, key: str) -> Optional[str]:
        val, _ = self.lookup_with_scope(key)
        return val

    def merged_dict(self) -> dict[str, str]:
        merged: dict[str, str] = {}
        merged.update(self.global_vars)
        merged.update(self.collection_vars)
        merged.update(self.folder_vars)
        merged.update(self.env_vars)
        merged.update(self.local_vars)
        return merged

    def resolve(self, text: str, recursive: bool = True) -> str:
        """Interpolate {{var}} placeholders with cycle-safe recursive depth limit."""
        if not text or "{{" not in text:
            return text

        max_passes = _MAX_RECURSION_DEPTH if recursive else 1
        current = text
        for _ in range(max_passes):
            changed = False

            def _replace(match: re.Match[str]) -> str:
                nonlocal changed
                var_name = match.group(1)
                val, scope = self.lookup_with_scope(var_name)
                if scope == "unresolved" or val is None:
                    return match.group(0)
                changed = True
                return val

            next_val = VAR_PATTERN.sub(_replace, current)
            current = next_val
            if not changed or "{{" not in current:
                break
        return current

    def inspect_text(self, text: str) -> dict[str, dict[str, object]]:
        """Return resolution metadata for every {{var}} token found in text."""
        info: dict[str, dict[str, object]] = {}
        if not text or "{{" not in text:
            return info
        for match in VAR_PATTERN.finditer(text):
            name = match.group(1)
            if name in info:
                continue
            val, scope = self.lookup_with_scope(name)
            is_secret = name in self.secret_keys
            if scope == "unresolved" or val is None:
                info[name] = {"value": "", "scope": "unresolved", "is_secret": False}
            else:
                resolved_val = self.resolve(val, recursive=True) if scope != "dynamic" else val
                info[name] = {
                    "value": "••••••••" if is_secret else resolved_val,
                    "scope": scope,
                    "is_secret": is_secret,
                }
        return info
