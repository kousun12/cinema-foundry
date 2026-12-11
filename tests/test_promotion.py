"""Unit tests for Cinema Foundry v2 PromotionEngine & lint hooks."""
import json
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "functions" / "promotion"))
from cf_promotion import CinemaPromotionEngine, run_cf_lint, validate_review_scores

SHA_A = "a" * 64


class FakeZo:
    def __init__(self, studio="cinema-foundry", max_rounds=3, reopens_used=0):
        self.studio = studio
        self.max_rounds = max_rounds
        self.reopens_used = reopens_used
        self.stage_meta = {}
        self.reviews = []
        self.canon = []
        self.reopens = {}
        self.files = {"site_films_json": {"id": "f_json", "revision": 2, "text": json.dumps({"films": [{"slug": "snail-express", "title": "The Snail Express"}]})}}

    def call(self, action, data, **kw):
        sql = data.get("sql") or (data.get("statements", [{}])[0].get("sql") if data.get("statements") else "")
        params = data.get("params") or (data.get("statements", [{}])[0].get("params") if data.get("statements") else [])
        if "FROM render_studio.pieces" in sql:
            return {"results": [{"rows": [[self.studio, "[]", "f_canon", "active", self.reopens_used]]}]}
        if "FROM render_studio.studio_envelopes" in sql:
            return {"results": [{"rows": [[self.max_rounds, 2, 4, 3, 60, 24, 1, 1920, 1080]]}]}
        if "SELECT metadata FROM render_studio.stage_runs" in sql:
            key = (params[0], params[1], params[2])
            return {"results": [{"rows": [[json.dumps(self.stage_meta[key])]] if key in self.stage_meta else []}]}
        if "INSERT INTO render_studio.stage_runs" in sql:
            self.stage_meta[(params[1], params[3], params[5])] = json.loads(params[16])
            return {"results": [{"rows": []}]}
        if "INSERT INTO render_studio.gate_reviews" in sql:
            self.reviews.append((params[0], params[4], params[5], params[6], params[12]))
            return {"results": [{"rows": [[params[0]]]}]}
        if "FROM render_studio.gate_reviews" in sql:
            if "verdict='approve'" in sql:
                rows = [[r[0], r[3]] for r in self.reviews if r[1] == params[1] and r[2] == params[2] and r[4] == "approve"]
            else:
                rows = [[r[0]] for r in self.reviews if r[1] == params[1] and r[2] == params[2]]
            return {"results": [{"rows": rows}]}
        if "FROM render_studio.active_canon_versions" in sql:
            return {"results": [{"rows": self.canon}]}
        if "SELECT id, version_num FROM render_studio.canon_versions" in sql:
            return {"results": [{"rows": []}]}
        if "INSERT INTO render_studio.reopen_requests" in sql:
            self.reopens[params[0]] = [params[1], params[2], params[4], "pending", params[6]]
            return {"results": [{"rows": []}]}
        if "FROM render_studio.reopen_requests" in sql:
            r = self.reopens.get(params[0])
            return {"results": [{"rows": [r] if r else []}]}
        if action == "zo.kb.list":
            return {"entries": []}
        if action == "zo.file.create":
            return {"id": "f_new", "current_version_id": "v1", "path": data["name"]}
        return {"results": [{"rows": []}]}


def make_engine(zo):
    return CinemaPromotionEngine(
        zo, database_id="db_test", workspace_id="ws_test", owner_user_id="owner_1",
        productions_folder_id="f_prod", site_folder_id="f_site", site_films_folder_id="f_films",
    )


def test_max_gate_rounds_consistent():
    eng = make_engine(FakeZo(max_rounds=3))
    for op, payload in (
        ("record_stage_run", {"piece_id": "p1", "stage": 2, "round": 4}),
        ("record_review", {"piece_id": "p1", "stage": 2, "round": 4, "critic_role": "story_critic", "critic_model": "google/gemini-4-neon", "rubric_version": "cf-v2", "verdict": "approve", "scores": {"meaning_and_subtext": 8}}),
        ("promote", {"piece_id": "p1", "stage": 2, "round": 4, "artifact": {"a": 1}}),
    ):
        try:
            eng.handle(op, payload, promoted_by="test")
            raise AssertionError(f"{op} allowed round 4 beyond max_gate_rounds=3")
        except ValueError as exc:
            assert "outside envelope" in str(exc)


def test_mechanical_bounce_does_not_consume_creative_round():
    eng = make_engine(FakeZo())
    r1 = eng.record_stage_run({"piece_id": "p1", "stage": 2, "round": 1, "artifact": {"piece_id": "p1"}})
    assert r1["consumed_creative_round"] is False
    assert r1["status"] == "lint_failed"
    assert r1["mechanical_bounce_count"] == 1
    r2 = eng.record_stage_run({"piece_id": "p1", "stage": 2, "round": 1, "artifact": {"piece_id": "p1", "title": "T", "theme_statement": "X", "treatment": "Body", "visual_language": {"p": 1}, "sonic_language": {"m": 1}}})
    assert r2["consumed_creative_round"] is True
    assert r2["status"] == "awaiting_review"
    assert r2["mechanical_bounce_count"] == 1


def test_reprojection_contract_and_unmotivated_asset_rejection():
    bad_bible = run_cf_lint(2, {
        "piece_id": "p1", "title": "T", "theme_statement": "X", "treatment": "Body",
        "visual_language": {"a": 1}, "sonic_language": {"b": 1},
        "catalog_primitives": [{"catalog_id": "echo"}],
    })
    assert not bad_bible["passed"]
    assert any("reprojection field" in e for e in bad_bible["errors"])

    bad_build = run_cf_lint(5, {
        "html_sha256": SHA_A, "html_bytes": 100000, "verify_summary": {"pass": True, "outbound_network": 0},
        "generated_assets": [{"asset_id": "img1", "kind": "image", "model": "google/gemini-3.1-flash-image"}],
    })
    assert not bad_build["passed"]
    assert any("unmotivated generated asset" in e for e in bad_build["errors"])
    assert any("retired model" in e for e in bad_build["errors"])


def test_anchor_attachment_and_score_reopen_owner_gate():
    eng = make_engine(FakeZo())
    try:
        eng.record_review({"piece_id": "p1", "stage": 7, "round": 1, "critic_role": "visual_critic", "critic_model": "openai/gpt-6.2-astra", "rubric_version": "cf-v2", "verdict": "approve", "scores": {"framing": 9}})
        raise AssertionError("expected error when Bible/keyframes missing at stage 7")
    except ValueError as exc:
        assert "attached_keyframes" in str(exc)

    ro = eng.request_reopen({"piece_id": "p1", "from_stage": 6, "target_layer": "score", "reason": "re-cut", "skip_task": True})
    assert ro["requires_human"] is True
    denied = eng.decide_reopen({"reopen_id": ro["reopen_id"], "approved": True, "decided_by": "agent_lead"})
    assert denied["accepted"] is False
    assert denied["reason"] == "owner_required_for_core_bible_or_score_reopen"


def test_cross_studio_refusal_and_score_bounds():
    eng = make_engine(FakeZo(studio="render-studio"))
    try:
        eng.record_stage_run({"piece_id": "rs_piece", "stage": 1, "round": 1})
        raise AssertionError("expected PermissionError on cross-studio access")
    except PermissionError:
        pass
    try:
        validate_review_scores({"taste": 11})
        raise AssertionError("expected score out of bounds error")
    except ValueError:
        pass


def test_owner_escalation_override_only_at_round_cap():
    zo = FakeZo(max_rounds=3)
    eng = make_engine(zo)
    eng.record_review({
        "piece_id": "p1", "stage": 6, "round": 3, "critic_role": "visual_critic",
        "critic_model": "openai/gpt-6.2-astra", "rubric_version": "cf-v2",
        "attached_bible": True, "attached_keyframes": True, "verdict": "escalate",
        "scores": {"overall": 6.1}, "skip_task": True,
    })
    art6 = {"attached_bible": True, "attached_keyframes": True, "keyframe_file_ids": ["kf1", "kf2"]}
    # Non-owner cannot override an escalated round
    non_owner = eng.promote({
        "piece_id": "p1", "stage": 6, "round": 3, "artifact": art6,
        "human_signoff": {"approved": True, "escalation_override": True, "decided_by": "agent_lead", "reason": "nope"},
    }, promoted_by="workflow")
    assert non_owner["promoted"] is False
    assert non_owner["reason"] == "missing_required_approving_reviews"

    # Owner cannot override before reaching max_gate_rounds
    too_early = eng.promote({
        "piece_id": "p1", "stage": 6, "round": 2, "artifact": art6,
        "human_signoff": {"approved": True, "escalation_override": True, "decided_by": "owner_1", "reason": "early"},
    }, promoted_by="workflow")
    assert too_early["promoted"] is False

    # Owner CAN resolve a round-cap escalation with an explicit recorded reason
    ok = eng.promote({
        "piece_id": "p1", "stage": 6, "round": 3, "artifact": art6,
        "human_signoff": {"approved": True, "escalation_override": True, "decided_by": "owner_1", "reason": "Accept look craft; proceed to Stage 6b edit room."},
    }, promoted_by="workflow")
    assert ok["promoted"] is True
    assert len(ok["gate_review_ids"]) == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("PASS:", name)
