"""계정 멈춤 (config paused: true, 2026-12-09 sabol.kka): 만들지도 내보내지도 않는다.
2026-12-31 sabol.kka 안전 재개(하루 2개)로 지금은 모든 계정이 paused: false 다."""
import dataclasses
import types as pytypes
from datetime import datetime, timedelta, timezone

import pytest

import pipeline
import publisher
from notify import CollectingNotifier
from settings import KST, PROJECT_ROOT, ConfigError, load_config
from store import MemoryStore
from tests.test_publisher import EXAM_OK, NOW, REAL, DRY, FakeApi, link_ok


def run(store, cfg, env=REAL, now=NOW):
    api = FakeApi()
    result = publisher.run_once(store, cfg, env=env, api=api, link_checker=link_ok, notifier=CollectingNotifier(),
                                now=now.astimezone(timezone.utc), exam_status=EXAM_OK, sleep=lambda _: None)
    return result, api


def test_no_account_is_paused_after_sabolkka_safe_resume():
    """2026-12-31 sabol.kka 안전 재개: 지금은 모든 계정이 paused: false 다 (다시 멈추려면 그 계정 config 를 true 로)."""
    assert load_config(PROJECT_ROOT / "accounts" / "sabolkka" / "config.yaml").paused is False
    assert load_config(PROJECT_ROOT / "config.yaml").paused is False
    for d in (PROJECT_ROOT / "accounts").iterdir():
        if (d / "config.yaml").is_file():
            assert load_config(d / "config.yaml").paused is False, d.name


def test_paused_must_be_a_boolean():
    import yaml
    from settings import parse_config
    raw = yaml.safe_load((PROJECT_ROOT / "config.yaml").read_text(encoding="utf-8"))
    with pytest.raises(ConfigError, match="paused"):
        parse_config({**raw, "paused": "yes"})


def test_paused_account_publishes_nothing_and_cancels_due_posts(cfg, make_post):
    cfg = dataclasses.replace(cfg, paused=True)
    store = MemoryStore()
    due = store.insert_post(make_post(scheduled_at=(NOW - timedelta(minutes=5)).astimezone(timezone.utc).isoformat()))
    later = store.insert_post(make_post(scheduled_at=(NOW + timedelta(hours=3)).astimezone(timezone.utc).isoformat()))
    result, api = run(store, cfg)
    assert result == {"action": "paused", "cancelled": 1} and api.calls == []
    assert store.get_post(due["id"])["status"] == "cancelled"          # 예약(pg_cron)이 이 글로 계속 깨우지 않게
    assert store.get_post(later["id"])["status"] == "approved"         # 아직 때가 안 된 글은 그대로
    assert [e["kind"] for e in store.events] == ["cancelled_paused"]


def test_paused_account_posts_no_pending_link_reply(cfg, make_post):
    cfg = dataclasses.replace(cfg, paused=True)
    store = MemoryStore()
    store.insert_post(make_post(status="published", variant="link_in_reply", threads_media_id="m1", scheduled_at=None,
                                reply_text=f"{cfg.disclosure_text}\n\nx",
                                published_at=(NOW - timedelta(hours=5)).astimezone(timezone.utc).isoformat()))
    result, api = run(store, cfg)
    assert result["action"] == "paused" and api.calls == []


def test_paused_dry_run_changes_nothing(cfg, make_post):
    cfg = dataclasses.replace(cfg, paused=True)
    store = MemoryStore()
    due = store.insert_post(make_post(scheduled_at=(NOW - timedelta(minutes=5)).astimezone(timezone.utc).isoformat()))
    result, api = run(store, cfg, env=DRY)
    assert result == {"action": "paused", "cancelled": 0} and api.calls == []
    assert store.get_post(due["id"])["status"] == "approved" and store.events == []


def test_paused_account_generates_nothing(cfg):
    cfg = dataclasses.replace(cfg, paused=True)
    called = []
    result = pipeline.run_generate(MemoryStore(), cfg, None, [], complete=lambda *a: called.append(1),
                                   review_call=lambda *a: called.append(1), notifier=CollectingNotifier(),
                                   now=NOW.astimezone(timezone.utc), env={})
    assert result == {"action": "paused", "posts": []} and called == []
