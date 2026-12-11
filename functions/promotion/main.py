"""Protected Cinema Foundry v2 Promotion Function entrypoint.

Reads workspace/database/folder IDs from sibling `config.json` (supplied at deploy time,
never committed with live IDs to the public repo). Sole writer of Cinema Foundry `canon/`,
`canon_versions` (for `studio='cinema-foundry'`), and `Site/` + `Site/films.json`.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from cf_promotion import CinemaPromotionEngine


class RuntimeZo:
    def __init__(self, context: Any, *, workspace_id: str, database_id: str):
        if getattr(context, "zo", None) is None:
            raise RuntimeError("execution client unavailable")
        self.client = context.zo
        self.ws_id = workspace_id
        self.db_id = database_id

    def call(self, action: str, data: dict[str, Any], *, version: int = 1, timeout: float = 90.0) -> dict[str, Any]:
        if "workspace_id" in data and data["workspace_id"] != self.ws_id:
            raise ValueError("wrong workspace")
        if action.startswith("zo.database.") and data.get("database_id") != self.db_id:
            raise ValueError("wrong database")
        resp = self.client.request(
            "POST",
            "/zo-system-api/v1/invoke",
            json_body={"action": action, "input": data, "options": {"version": version}},
            deadline_seconds=time.time() + timeout,
        )
        if resp.get("error"):
            raise RuntimeError(json.dumps(resp["error"]))
        return resp["result"]


def _load_config() -> dict[str, str]:
    with open(os.path.join(os.path.dirname(__file__), "config.json"), encoding="utf-8") as fh:
        return json.load(fh)


def handler(input: dict[str, Any], context: Any) -> dict[str, Any]:
    cfg = _load_config()
    op = input["operation"]
    payload = json.loads(input["payload_json"]) if isinstance(input.get("payload_json"), str) else (input.get("payload") or {})
    zo = RuntimeZo(context, workspace_id=cfg["workspace_id"], database_id=cfg["database_id"])
    engine = CinemaPromotionEngine(
        zo,
        database_id=cfg["database_id"],
        workspace_id=cfg["workspace_id"],
        owner_user_id=cfg["owner_user_id"],
        productions_folder_id=cfg["productions_folder_id"],
        site_folder_id=cfg["site_folder_id"],
        site_films_folder_id=cfg["site_films_folder_id"],
        films_json_file_id=cfg.get("films_json_file_id"),
    )
    promoted_by = f"cf_fn_run:{getattr(context, 'run_id', 'unknown')}"
    try:
        res = engine.handle(op, payload, promoted_by=promoted_by)
        return {"ok": True, "operation": op, "result_json": json.dumps(res, sort_keys=True)}
    except Exception as exc:
        return {"ok": False, "operation": op, "result_json": json.dumps({"error": str(exc)})}
