import json
import time

from quotaring import i18n, viewmodel
from quotaring.aggregate import aggregate, daily_totals
from quotaring.model import LocalUsage, ProviderSnapshot, Quota, QuotaWindow, State, Tokens, UsageEvent

NOW = time.time()


def snap(pid="claude", local=State.OK, quota=State.OK, windows=None):
    events = [UsageEvent(NOW - 60, "model-a", Tokens(input=1500, output=20)),
              UsageEvent(NOW - 3 * 86400, "model-b", Tokens(input=10))]
    loc = LocalUsage(local, aggregate(events, NOW) if local in (State.OK, State.STALE) else [],
                     daily=daily_totals(events, NOW), files=2, updated_at=NOW - 5)
    if windows is None:
        windows = [QuotaWindow("five_hour", "5-hour session", 41.0, NOW + 3600, 300),
                   QuotaWindow("seven_day", "Weekly", 4.0, NOW + 6 * 86400, 10080)]
    q = Quota(quota, windows if quota in (State.OK, State.STALE) else [], plan="Pro",
              source="claude CLI get_usage (experimental, undocumented)",
              extra={"weekly_breakdown": [{"key": "chat", "label": "Chats", "percent": 2.0}]},
              detail="" if quota == State.OK else "Provider timed out", updated_at=NOW - 5)
    return ProviderSnapshot(pid, "Claude Code", loc, q)


def test_widget_view_is_json_and_complete():
    i18n.set_language("en")
    v = json.loads(json.dumps(viewmodel.widget_view([snap()], NOW)))
    assert v["ring"] == {"available": True, "used": 41, "remaining": 59, "level": "ok", "limited": False,
                         "label": "Claude Code · 5-hour session"}
    claude = v["limits"][0]
    assert [(w["label"], w["tag"], w["remaining"]) for w in claude["windows"]] == [("5 hours", "5h", 59), ("Weekly", "W", 96)]
    assert claude["plan"] == "Pro" and claude["color"] == viewmodel.COLORS["claude"]
    assert v["tokens"]["data"]["all"]["periods"]["today"]["models"][0]["name"] == "model-a"
    assert set(v["labels"]) == {"title", "refresh", "settings"}


def test_ring_ignores_windows_past_reset_and_unverified_quota():
    i18n.set_language("en")
    passed = snap(windows=[QuotaWindow("w", "Weekly", 99.0, NOW - 10, 10080),
                           QuotaWindow("s", "5-hour session", 12.0, NOW + 60, 300)])
    assert viewmodel.ring([passed], NOW)["used"] == 12
    assert not viewmodel.ring([snap(quota=State.UNAVAILABLE)], NOW)["available"]


def test_states_hidden_stale_and_unavailable():
    i18n.set_language("en")
    assert viewmodel.limits_view([snap("codex", State.NOT_INSTALLED, State.NOT_INSTALLED)], NOW) == []
    # A leftover data folder with no recent usage and no CLI: still nothing to show.
    empty = ProviderSnapshot("codex", "Codex", LocalUsage(State.OK, daily=[["2026-10-30", 0]]), Quota(State.NOT_INSTALLED))
    assert viewmodel.limits_view([empty], NOW) == []
    assert viewmodel.limits_view([snap("codex", State.OK, State.NOT_INSTALLED)], NOW) != []  # used, CLI gone
    stale = viewmodel.limits_view([snap(quota=State.STALE)], NOW)[0]
    assert all(w["dim"] for w in stale["windows"]) and stale["note"].startswith("updated")
    unavailable = viewmodel.limits_view([snap(quota=State.UNAVAILABLE)], NOW)[0]
    assert unavailable["windows"] == [] and unavailable["message"] == "No limit data"


def test_model_name():
    assert viewmodel.model_name("claude-opus-5-5") == "Opus 5.5"
    assert viewmodel.model_name("claude-sonnet-4-5-20250929") == "Sonnet 4.5"
    assert viewmodel.model_name("gpt-5.1-codex") == "GPT-5.1-Codex"
    assert viewmodel.model_name("o3-mini") == "o3-mini"
    assert viewmodel.model_name("claude-opus-5-5-medium") == "Opus 5.5"
    assert viewmodel.model_name("gemini-3.8-flash-n") == "Gemini 3.8 Flash"
    assert viewmodel.model_name("gemini-4-argon-trial") == "Gemini 4 Argon"
    assert viewmodel.model_name("gemini-pro-default") == "Gemini Pro"
    assert viewmodel.model_name("gemini-4-neon") == "Gemini 4 Neon"  # a new name needs no list
    assert viewmodel.model_name("gemini-4-hydrogen-tiered-high") == "Gemini 4 Hydrogen"
    assert viewmodel.model_name("gemini-4-argon-e") == "Gemini 4 Argon"


def test_tokens_view_prefers_provider_display_names():
    snap_ = ProviderSnapshot("antigravity", "Antigravity", LocalUsage(State.OK, aggregate(
        [UsageEvent(NOW - 60, "gemini-pro-default", Tokens(input=10))], NOW),
        names={"gemini-pro-default": "Gemini 3.1 Pro"}), Quota(State.OK))
    rows = viewmodel.tokens_view([snap_], NOW)["data"]["antigravity"]["periods"]["today"]["models"]
    assert [r["name"] for r in rows] == ["Gemini 3.1 Pro"]


def test_cost_at_api_prices():
    from quotaring import pricing
    t = Tokens(input=1_000_000, output=1_000_000, cache_read=10_000_000, cache_write=1_000_000)
    assert pricing.cost("claude-opus-5-5", t) == 4 + 20 + 2 + 5
    assert pricing.cost("claude-opus-4-7", t) == 5 + 25 + 5 + 6.25
    assert pricing.cost("gemini-3.8-flash-n", Tokens(input=1_000_000)) == 0.75
    assert pricing.cost("mystery", t) is None
    snap_ = ProviderSnapshot("claude", "Claude Code", LocalUsage(State.OK, aggregate(
        [UsageEvent(NOW - 60, "claude-opus-5-5", Tokens(input=500_000, output=100_000))], NOW)), Quota(State.OK))
    today = viewmodel.tokens_view([snap_], NOW)["data"]["claude"]["periods"]["today"]
    assert today["costText"] == "$4.00" and not today["unpriced"]
    assert today["models"][0]["cost"] == "$4.00" and today["models"][0]["parts"]["output"] == "100K"
    assert today["providers"] == [{"name": "Claude", "color": viewmodel.COLORS["claude"], "text": "600K",
                                   "cost": "$4.00"}]


def test_ring_is_tightest_current_limit():
    i18n.set_language("en")
    r = viewmodel.ring([snap()], NOW)
    assert r == {"available": True, "used": 41, "remaining": 59, "level": "ok", "limited": False,
                 "label": "Claude Code · 5-hour session"}
    low = snap(windows=[QuotaWindow("w", "Weekly", 93.0, NOW + 60, 10080)])
    assert viewmodel.ring([low], NOW)["level"] == "bad"
    lim = snap(windows=[QuotaWindow("five_hour", "5-hour session", 20.0, NOW + 60, 300, limited=True)])
    assert viewmodel.ring([lim], NOW)["remaining"] == 0 and viewmodel.ring([lim], NOW)["limited"]
    assert not viewmodel.ring([snap(quota=State.UNAVAILABLE)], NOW)["available"]


def test_limits_view_is_short():
    i18n.set_language("en")
    v = viewmodel.limits_view([snap(), snap("codex", State.NOT_INSTALLED, State.NOT_INSTALLED),
                               snap("antigravity", quota=State.NOT_AUTHENTICATED)], NOW)
    assert [p["id"] for p in v] == ["claude", "antigravity"]  # not installed: hidden
    assert v[0]["name"] == "Claude" and v[0]["windows"][0]["label"] == "5 hours"
    assert v[0]["windows"][0]["remaining"] == 59
    assert v[1]["message"] == "Not signed in · run antigravity login" and v[1]["level"] == "bad"


def test_tokens_view_groups_and_periods():
    i18n.set_language("en")
    t = viewmodel.tokens_view([snap(), snap("codex")], NOW)
    assert [g["key"] for g in t["groups"]] == ["all", "claude", "codex"]
    all7 = t["data"]["all"]["periods"]["7d"]
    assert all7["total"] == 2 * (1520 + 10)
    # The same model under two providers stays two rows: their prices can differ.
    assert [(m["name"], m["provider"]) for m in all7["models"]] == [
        ("model-a", "Claude"), ("model-a", "Claude"), ("model-b", "Claude"), ("model-b", "Claude")]
    assert all7["unpriced"] and all7["costText"] == "$0.00" and all7["models"][0]["cost"] == "—"
    assert len(t["data"]["claude"]["daily"]) == 7
    assert json.loads(json.dumps(viewmodel.widget_view([snap()], NOW)))["ring"]["available"]


def test_antigravity_models_grouped_by_shared_quota_pool():
    i18n.set_language("en")
    windows = [QuotaWindow("g5", "5-hour session · Gemini", 10.0, NOW + 3600, 300),
               QuotaWindow("gw", "Weekly · Gemini", 1.0, NOW + 5 * 86400, 10080),
               QuotaWindow("p5", "5-hour session · Claude and GPT", 0.0, None, 300),
               QuotaWindow("pw", "Weekly · Claude and GPT", 12.0, NOW + 5 * 86400, 10080),
               QuotaWindow("aw", "Weekly · Gemini 4 Argon", 22.0, NOW + 5 * 86400, 10080)]
    q = Quota(State.OK, windows, extra={"models": [
        {"name": "Gemini 4 Argon", "windows": ["aw"]}, {"name": "Gemini 3.8 Flash", "windows": ["g5", "gw"]},
        {"name": "Claude Opus 5.5", "windows": ["p5", "pw"]}, {"name": "Claude Sonnet 5.5", "windows": ["p5", "pw"]}]})
    item = viewmodel.limits_view([ProviderSnapshot("antigravity", "Antigravity", LocalUsage(State.OK), q)], NOW)[0]
    rows = item["windows"]
    assert [(r["label"], r["tag"], r["remaining"], r["members"]) for r in rows] == [
        ("Gemini 4 Argon", "GA", 78, []),
        ("Gemini 3.8 Flash", "GF", 90, []),
        ("Claude and GPT", "CA", 88, ["Claude Opus 5.5", "Claude Sonnet 5.5"]),
    ]
    assert [w["tag"] for w in rows[1]["pair"]] == ["5h", "W"] and len(rows[0]["pair"]) == 1
    assert [w["short"] for w in rows[1]["pair"]] == ["5 hours", "Weekly"]  # the ring's name on hover
    assert rows[2]["pair"][0]["reset"] == "Ready"  # unused window with no reset time
    assert rows[2]["reset"].startswith("W · ")
    # A previously saved tray/pinned model name inside a grouped pool still resolves to that pool.
    r = viewmodel.chosen_ring([item], "antigravity", "Claude Sonnet 5.5", None)
    assert r is not None and r["remaining"] == 88 and r["label"] == "Antigravity · Claude and GPT"
    json.dumps(item)


def test_tray_follows_the_chosen_provider():
    low = snap()
    v = viewmodel.widget_view([low], NOW, tray_provider=low.provider_id)
    assert v["ring"]["label"].startswith(low.name.replace(" Code", ""))
    assert viewmodel.widget_view([low], NOW, tray_provider="nobody")["ring"] == viewmodel.ring([low], NOW)


def test_tray_shows_the_chosen_model_before_the_pinned_one():
    limits = [{"id": "antigravity", "name": "Antigravity", "windows": [
        {"label": "Claude Opus 5.5", "used": 100, "remaining": 0, "limited": True, "dim": False},
        {"label": "Gemini 3.8 Flash", "used": 1, "remaining": 99, "limited": False, "dim": False},
        {"label": "Gemini 4 Argon", "used": 77, "remaining": 23, "limited": False, "dim": False}]}]
    assert viewmodel.chosen_ring(limits, "antigravity", "", None)["remaining"] == 0  # tightest
    assert viewmodel.chosen_ring(limits, "antigravity", "", "Gemini 4 Argon")["remaining"] == 23  # pinned
    r = viewmodel.chosen_ring(limits, "antigravity", "Gemini 3.8 Flash", "Gemini 4 Argon")
    assert r["remaining"] == 99 and r["label"] == "Antigravity · Gemini 3.8 Flash"
    assert viewmodel.chosen_ring(limits, "codex", "", None) is None


def test_model_specific_limits_never_take_the_rings():
    """A new per-model limit ("Weekly · Fable"), even reported first, goes below the rings."""
    import time as _t
    from quotaring.model import LocalUsage, ProviderSnapshot, Quota, QuotaWindow, State
    now = _t.time()
    q = Quota(State.OK, [
        QuotaWindow("fable", "Weekly · Fable", 0.0, now + 86400, 10080),
        QuotaWindow("seven_day", "Weekly", 67.0, now + 86400, 10080),
        QuotaWindow("five_hour", "5-hour session", 1.0, now + 3600, 300),
    ], plan="Pro")
    snap = ProviderSnapshot("claude", "Claude Code", LocalUsage(State.OK), q)
    rows = viewmodel.limits_view([snap], now)[0]["windows"]
    assert [r["remaining"] for r in rows] == [99, 33, 100]
    assert not any(r.get("pair") for r in rows)  # stays a two-ring card, not per-model rows


def _focus_snap(now):
    from quotaring.model import LocalUsage, ProviderSnapshot, Quota, QuotaWindow, State
    q = Quota(State.OK, [
        QuotaWindow("five_hour", "5-hour session", 1.0, now + 3600, 300),
        QuotaWindow("seven_day", "Weekly", 67.0, now + 86400, 10080),
        QuotaWindow("fable", "Weekly · Fable", 0.0, now + 86400, 10080),
    ], plan="Pro")
    return ProviderSnapshot("claude", "Claude Code", LocalUsage(State.OK), q)


def test_ring_focus_picks_the_chosen_kind():
    import time as _t
    now = _t.time()
    snaps = [_focus_snap(now)]
    assert viewmodel.ring(snaps, now)["remaining"] == 33  # lowest
    assert viewmodel.ring(snaps, now, "5h")["remaining"] == 99
    assert viewmodel.ring(snaps, now, "weekly")["remaining"] == 33
    limits = viewmodel.limits_view(snaps, now)
    assert viewmodel.chosen_ring(limits, "claude", focus="5h")["remaining"] == 99
    assert viewmodel.pick(limits[0]["windows"], "weekly")["label"] == viewmodel.tr_label("Weekly")


def test_per_model_limit_is_a_sub_row_of_its_general_one():
    import time as _t
    now = _t.time()
    rows = viewmodel.limits_view([_focus_snap(now)], now)[0]["windows"]
    assert "sub" not in rows[1] and rows[2]["sub"] == "Fable" and rows[2]["sameReset"] is True


def test_pool_choice_survives_missing_windows_and_the_ide_cache():
    i18n.set_language("en")
    five = QuotaWindow("antigravity:3p-5h", "5-hour session · Claude and GPT", 5.0, NOW + 3600, 300)
    week = QuotaWindow("antigravity:3p-weekly", "Weekly · Claude and GPT", 12.0, NOW + 86400, 10080)
    gem = QuotaWindow("antigravity:gemini-weekly", "Weekly · Gemini", 60.0, NOW + 86400, 10080)  # the tightest

    def limits(windows, models=True):
        pool = [w.key for w in windows if w.label.endswith("Claude and GPT")]
        extra = {"models": [{"name": "Gemini Neon", "windows": [gem.key]},
                            {"name": "Claude Opus 5.5", "windows": pool},
                            {"name": "Claude Sonnet 5.5", "windows": pool}]} if models else {}
        return viewmodel.limits_view([ProviderSnapshot(
            "antigravity", "Antigravity", LocalUsage(State.OK), Quota(State.OK, windows, extra=extra))], NOW)

    def chosen(view, saved):
        return viewmodel.chosen_ring(view, "antigravity", saved)["label"]

    live = limits([five, week, gem])
    key = next(w["key"] for w in live[0]["windows"] if w["label"] == "Claude and GPT")
    cache = limits([QuotaWindow(f"antigravity:{n}", n, u, NOW + 3600)
                    for n, u in (("Gemini Neon", 60.0), ("Claude Opus 5.5", 12.0))], models=False)
    assert chosen(live, key) == "Antigravity · Claude and GPT"
    assert chosen(limits([week, gem]), key) == "Antigravity · Claude and GPT"  # no 5-hour window
    assert chosen(limits([five, week, gem], models=False), key).endswith("Claude and GPT")  # no model list
    assert chosen(cache, key) == "Antigravity · Claude Opus 5.5"  # Antigravity closed
    # And the other way: chosen while it was closed, or before the models were known.
    for saved in ("antigravity:Claude Opus 5.5", five.key):
        assert chosen(live, saved) == "Antigravity · Claude and GPT"
