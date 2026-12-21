"""Display-ready, localized view of the snapshots: the tray popup's data.

Quota only when provider-reported, local tokens labeled as local, explicit state texts
otherwise. No Qt imports, so it can be unit tested directly.
"""

from __future__ import annotations

import re
from datetime import date, datetime

from . import __version__, pricing
from .i18n import language, tr, tr_label
from .model import ProviderSnapshot, State, Tokens
from .ui import format as fmt

COLORS = {"claude": "#d97757", "codex": "#10a37f", "antigravity": "#4285f4"}
SHORT_WINDOW = {"5-hour session": "5 hours"}
RING_TAG = {"5-hour session": "5h", "Weekly": "W", "Monthly": "M"}  # label written on the ring itself
SHORT_PERIODS = (("today", "Today"), ("5h", "5 hours"), ("7d", "7 days"), ("30d", "30 days"), ("all", "All"))
MONTHS_TR = ("Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara")
MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
CHART_DAYS = 7


# Variant and thinking-level tags in model ids; any other word is part of the model's name, so
# new model names ("gemini-4-neon") need no list.
VARIANT_TAGS = {"default", "trial", "tiered", "preview", "exp", "experimental", "latest",
                "minimal", "low", "medium", "high", "xhigh", "max", "thinking"}


def model_name(model: str) -> str:
    """'claude-opus-5-5' -> 'Opus 5.5', 'gemini-3.8-flash-n' -> 'Gemini 3.8 Flash',
    'gpt-5.5-codex' -> 'GPT-5.5-Codex'; others unchanged. A provider's own display name for
    the id (LocalUsage.names) is preferred over this where there is one."""
    if model.startswith("gemini-"):
        # Antigravity tags variants ("-n", "-e", "-trial", "-default"); they are one model to the user.
        keep = [p for p in model[7:].split("-")
                if re.fullmatch(r"\d+(\.\d+)*", p) or (len(p) > 1 and p.isalpha() and p not in VARIANT_TAGS)]
        return " ".join(["Gemini"] + [p.capitalize() for p in keep])
    if model.startswith("gpt-"):
        return "GPT-" + "-".join(p if p[:1].isdigit() else p.capitalize() for p in model[4:].split("-"))
    if not model.startswith("claude-"):
        return model
    parts = [p for p in model[7:].split("-")
             if not re.fullmatch(r"\d{8}", p) and p not in ("low", "medium", "high", "xhigh", "max")]
    words = [p.capitalize() for p in parts if not p.isdigit()]
    nums = [p for p in parts if p.isdigit()]
    return " ".join(words + ([".".join(nums)] if nums else [])) or model


def _limit_message(snap: ProviderSnapshot) -> str:
    q = snap.quota
    if q.state == State.NOT_AUTHENTICATED:
        return tr("Not signed in · run {cmd} login").format(cmd=snap.provider_id)
    if q.state == State.UNSUPPORTED:
        return tr("No plan limits for this account")
    if q.state == State.RATE_LIMITED:
        return tr("Limit check paused, retrying soon")
    if q.state == State.PENDING:
        return tr("Loading…")
    return tr("No limit data")


def _initials(label: str) -> str:
    """Ring tag for a per-model limit: 'Claude Opus 5.5' -> 'CO', 'GPT-OSS 120B' -> 'GO'."""
    words = [w for w in re.split(r"[\s\-·]+", label) if w[:1].isalpha()]
    return "".join(w[0].upper() for w in words[:2]) or label[:2]


KINDS = {"5-hour session": "5h", "Weekly": "weekly"}  # what the ring-focus setting can pick


def pick(windows: list[dict], focus: str = "auto") -> dict | None:
    """The limit a ring's number shows: the chosen kind (5 hours, weekly) when the provider has
    it, else the tightest. General limits come before per-model ones, so the first match wins."""
    if not windows:
        return None
    if focus != "auto":
        hit = next((w for w in windows if w.get("kind") == focus and not w.get("dim")), None)
        if hit:
            return hit
    live = [w for w in windows if not w.get("dim")] or windows
    return min(live, key=lambda w: (not w["limited"], w["remaining"]))


def ring_order(windows):
    """General limits first, shortest window first; per-model ones ("Weekly · Fable") after.

    The first two go on a card's rings, so a provider that adds or reorders model-specific
    limits never pushes its 5-hour and weekly limits off them.
    """
    return sorted(windows, key=lambda w: (" · " in w.label, w.window_minutes or float("inf")))


def row_matches(row: dict, target: str | None) -> bool:
    """True when `target`, a saved pin or tray choice, means this row. Same rules as Theme.js rowMatches.

    A pool is saved as "group:<name>|<model>|...": the name finds it whichever of its windows are
    reported, the models find it in the IDE's cache, which has one limit per model and no groups.
    """
    if not target:
        return False
    if target.startswith("group:"):
        group, *models = target[len("group:"):].split("|")
        return row["group"] == group if row.get("group") else row.get("label") in models
    return (row.get("key") == target or row.get("label") == target
            or target in (row.get("aliases") or ())
            or target in (row.get("members") or ()))


def _model_rows(q, ordered, windows: list[dict]) -> list[dict]:
    """Antigravity: one row per distinct quota pool, with its limits as the ring pair (5h, weekly).

    Models that share the exact same quota bucket (e.g. six Gemini models on one pool) are grouped
    into a single row with `members` listing the models in that pool, avoiding repeated identical rows.
    """
    by_key = {w.key: (w, v) for w, v in zip(ordered, windows)}
    pools: dict[tuple[str, ...], list[str]] = {}
    for m in q.extra.get("models") or []:
        keys = tuple(k for k in m.get("windows", []) if k in by_key)
        if not keys:
            continue
        names = pools.setdefault(keys, [])
        if m["name"] not in names:
            names.append(m["name"])
    rows = []
    for keys, members in pools.items():
        pair = [by_key[k][1] for k in keys]
        live = [w for w in pair if not w["dim"]] or pair
        tight = min(live, key=lambda w: (not w["limited"], w["remaining"]))
        raw_label = by_key[keys[0]][0].label
        group_name = raw_label.split(" · ", 1)[1] if " · " in raw_label else members[0]
        tr_group = tr_label(group_name)
        if len(members) == 1:
            label = members[0]
            group_members: list[str] = []
        else:
            label = tr_group
            group_members = members
        # Other ways this pool may have been saved: a model or group name, a model's key in the
        # IDE's cache, or one of its windows' keys (while the model list was not known).
        aliases = list(dict.fromkeys([label, *members, tr_group, group_name,
                                      *(f"antigravity:{m}" for m in members), *keys]))
        rows.append({**tight, "key": "|".join([f"group:{group_name}", *members]), "group": group_name, "label": label, "tag": _initials(label),
                     "members": group_members, "aliases": aliases,
                     "reset": f"{tight['tag']} · {tight['reset']}", "pair": pair})
    return rows


def limits_view(snaps, now: float) -> list[dict]:
    out = []
    for s in snaps:
        q, loc = s.quota, s.local
        # No CLI to ask and nothing recorded (an old, empty data folder counts as nothing).
        if q.state in (State.NOT_INSTALLED, State.DISABLED) and (
                loc.state in (State.NOT_INSTALLED, State.DISABLED) or not any(n for _d, n in loc.daily)):
            continue
        item = {"id": s.provider_id, "name": s.name.replace(" Code", ""), "plan": q.plan or "",
                "color": COLORS.get(s.provider_id, "#888888"),
                "windows": [], "message": "", "level": "info", "note": ""}
        if q.windows and q.state in (State.OK, State.STALE):
            ordered = ring_order(q.windows)
            for w in ordered:
                label = tr_label(w.label)
                label = tr(SHORT_WINDOW[w.label]) if w.label in SHORT_WINDOW else label
                passed = w.resets_at is not None and w.resets_at <= now
                limited = w.active_limit(now)
                used = 100.0 if limited else w.used_percent
                base = w.label.split(" · ")[0]
                reset_text = tr("Ready") if (w.resets_at is None and not limited and used == 0) else fmt.resets(w.resets_at, now)
                item["windows"].append({
                    "key": w.key,
                    "label": label, "tag": tr(RING_TAG[base]) if base in RING_TAG else _initials(label),
                    "short": tr(SHORT_WINDOW.get(base, base)),  # "5 hours", "Weekly": what a ring is
                    "used": round(used), "remaining": round(max(0.0, 100 - used)),
                    "limited": limited, "dim": not limited and (passed or q.state == State.STALE),
                    "reset": reset_text, "kind": KINDS.get(base, "")})
                if " · " in w.label:  # a per-model limit ("Weekly · Fable"): listed under its general one
                    item["windows"][-1].update(group=w.label.split(" · ", 1)[1],
                                               sub=tr_label(w.label.split(" · ", 1)[1]),
                                               subOf=tr(SHORT_WINDOW.get(base, base)))
            models = _model_rows(q, ordered, item["windows"])
            if models:
                item["windows"] = models
            else:
                general = {w["kind"]: w for w in item["windows"] if w["kind"] and "sub" not in w}
                for w in item["windows"]:
                    parent = general.get(w["kind"]) if "sub" in w else None
                    w["sameReset"] = bool(parent and parent["reset"] == w["reset"])
            if q.state == State.STALE:
                item["note"] = tr("updated {age}").format(age=fmt.age(q.updated_at, now))
        else:
            item["message"] = _limit_message(s)
            item["level"] = "bad" if q.state == State.NOT_AUTHENTICATED else "muted"
        out.append(item)
    return out


def limits_tooltip(limits: list[dict], remaining: bool = True) -> str:
    """Tray tooltip: each provider's limits as what is left (or used), else why there are none."""
    lines = []
    for p in limits:
        if not p["windows"]:
            lines.append(f"{p['name']}: {p['message']}")
            continue
        parts = []
        for w in p["windows"]:
            value = tr("Limit reached") if w["limited"] else (
                f"{fmt.pct(w['remaining'])} {tr('left')}" if remaining else f"{fmt.pct(w['used'])} {tr('used')}")
            parts.append(f"{w['label']} {value}")
        lines.append(f"{p['name']}: " + " · ".join(parts))
    return "\n".join(lines)


def ring(snaps, now: float, focus: str = "auto") -> dict:
    """The tightest current limit across providers: what the panel ring shows. With a focus
    (5 hours, weekly) only limits of that kind count, when any provider has one."""
    worst = None
    snaps = list(snaps)
    if focus != "auto" and any(
            KINDS.get(w.label.split(" · ")[0]) == focus for s in snaps
            if s.quota.state in (State.OK, State.STALE) for w in s.quota.windows):
        kinds = {focus}
    else:
        kinds = None
    for s in snaps:
        if s.quota.state not in (State.OK, State.STALE):
            continue
        for w in s.quota.windows:
            if kinds and KINDS.get(w.label.split(" · ")[0]) not in kinds:
                continue
            if w.resets_at is not None and w.resets_at <= now:
                continue
            used = 100.0 if w.active_limit(now) else w.used_percent
            if worst is None or used > worst[0]:
                worst = (used, w.active_limit(now), s.name, tr_label(w.label))
    if worst is None:
        return {"available": False, "used": 0, "remaining": 0, "level": "muted", "limited": False, "label": ""}
    used, limited, name, label = worst
    remaining = max(0.0, 100 - used)
    level = "bad" if limited or remaining <= 10 else "warn" if remaining <= 30 else "ok"
    return {"available": True, "used": round(used), "remaining": round(remaining), "level": level,
            "limited": limited, "label": f"{name} · {label}"}


def chosen_ring(limits: list[dict], provider: str, *labels: str | None, focus: str = "auto") -> dict | None:
    """The ring of the provider chosen for the tray: the first of `labels` it has (the model
    chosen for the tray, then the pinned one), else its tightest limit.
    None when it has no usable limit, so the caller falls back to the overall tightest."""
    item = next((p for p in limits if p["id"] == provider), None)
    live = [w for w in (item["windows"] if item else []) if not w["dim"]]
    if not live:
        return None
    w = next((x for lb in labels if lb for x in live if row_matches(x, lb)), None) or pick(live, focus)
    if w.get("pair"):  # a model (Antigravity): its 5-hour or weekly limit, as chosen
        w = {**(pick(w["pair"], focus) or w), "label": w["label"]}
    level = "bad" if w["limited"] or w["remaining"] <= 10 else "warn" if w["remaining"] <= 30 else "ok"
    return {"available": True, "used": w["used"], "remaining": w["remaining"], "level": level,
            "limited": w["limited"], "label": f"{item['name']} · {w['label']}"}


def _day_label(day: str) -> str:
    d = date.fromisoformat(day)
    # Fixed names, not strftime: the process locale (set by Qt) is not the UI language.
    return f"{d.day} {MONTHS_TR[d.month - 1]}" if language() == "tr" else f"{MONTHS_EN[d.month - 1]} {d.day}"


def _usd(v: float | None) -> str:
    if v is None:
        return "—"
    return f"${v:,.0f}" if v >= 100 else f"${v:,.2f}" if v >= 0.01 or v == 0 else "<$0.01"


def _parts(t: Tokens) -> dict:
    return {"input": fmt.tokens(t.input), "output": fmt.tokens(t.output),
            "cacheRead": fmt.tokens(t.cache_read), "cacheWrite": fmt.tokens(t.cache_write)}


def tokens_view(snaps, now: float) -> dict:
    """Local token totals per provider and for all of them, per period, plus a 7-day chart.

    Each model and total also carries its input / output / cache split and what it would cost
    at API list prices (models without a known price add nothing and are flagged).
    """
    usable = [s for s in snaps if s.local.state in (State.OK, State.STALE) and s.local.periods]
    groups = [("all", tr("All"), "", usable)] + [
        (s.provider_id, s.name.replace(" Code", ""), COLORS.get(s.provider_id, "#888888"), [s]) for s in usable]
    data = {}
    for key, _label, _color, members in groups:
        periods = {}
        for pkey, _plabel in SHORT_PERIODS:
            total, models, providers, unpriced = Tokens(), {}, [], False
            for s in members:
                per = s.local.period(pkey)
                if not per:
                    continue
                total.add(per.total)
                spent, pname = 0.0, s.name.replace(" Code", "")
                for m, t in per.by_model.items():
                    usd = pricing.cost(m, t)
                    unpriced |= usd is None and t.total > 0
                    spent += usd or 0.0
                    shown = s.local.names.get(m) or model_name(m)
                    row = models.setdefault((shown, s.provider_id, pname), [Tokens(), 0.0, True])
                    row[0].add(t)
                    row[1] += usd or 0.0
                    row[2] &= usd is not None
                if per.total.total > 0:
                    providers.append({"name": pname, "color": COLORS.get(s.provider_id, "#888888"),
                                      "text": fmt.tokens(per.total.total), "cost": _usd(spent)})
            rows = sorted(models.items(), key=lambda kv: kv[1][0].total, reverse=True)
            top = rows[0][1][0].total if rows else 0
            cost = sum(r[1] for _k, r in rows)
            periods[pkey] = {
                "total": total.total, "totalText": fmt.tokens(total.total), "parts": _parts(total),
                "cost": cost, "costText": _usd(cost), "unpriced": unpriced, "providers": providers,
                "models": [{"name": n, "provider": pname, "text": fmt.tokens(t.total),
                            "ratio": t.total / top if top else 0,
                            "cost": _usd(usd if priced else None), "parts": _parts(t),
                            "color": COLORS.get(pid, "#888888")}
                           for (n, pid, pname), (t, usd, priced) in rows if t.total > 0]}
        days: dict[str, int] = {}
        for s in members:
            for d, v in (s.local.daily or [])[-CHART_DAYS:]:
                days[d] = days.get(d, 0) + v
        peak = max(days.values(), default=0)
        data[key] = {"periods": periods, "daily": [
            {"label": _day_label(d), "value": v, "text": fmt.tokens(v), "ratio": v / peak if peak else 0}
            for d, v in sorted(days.items())], "peakText": fmt.tokens(peak), "halfText": fmt.tokens(peak / 2)}
    return {"groups": [{"key": k, "label": label, "color": c} for k, label, c, _m in groups],
            "periods": [{"key": k, "label": tr(label)} for k, label in SHORT_PERIODS], "data": data}


def widget_view(snapshots, now: float, tray_provider: str = "", pinned: dict | None = None,
                tray_label: str = "", focus: str = "auto") -> dict:
    snaps = list(snapshots)
    limits = limits_view(snaps, now)
    return {
        "ring": (tray_provider and chosen_ring(limits, tray_provider, tray_label, (pinned or {}).get(tray_provider),
                                               focus=focus))
        or ring(snaps, now, focus),
        "trayProvider": tray_provider,
        "limits": limits,
        "tokens": tokens_view(snaps, now),
        "text": {"limits": tr("Limits"), "tokens": tr("Tokens"), "left": tr("left"), "used": tr("used"),
                 "limitReached": tr("Limit reached"), "reached": tr("Reached"),
                 "trayTip": tr("Show in the tray"), "updated": tr("Updated {time}").format(
                     time=datetime.fromtimestamp(now).strftime("%H:%M")),
                 "localOnly": tr("From local Claude Code, Codex and Antigravity logs; not account quota."),
                 "total": tr("Total tokens · {period}"), "daily": tr("Daily"), "byModel": tr("By model"),
                 "noData": tr("No usage recorded in this period"), "noLimits": tr("No limit data yet"),
                 "tokenUsage": tr("Token usage"), "back": tr("Back"), "details": tr("Details"),
                 "apiCost": tr("≈ {cost} at API prices, cache included"),
                 "unpriced": tr("Models without a known price are not counted."),
                 "priceNote": tr("API list prices ({date}); subscriptions are not billed per token.").format(
                     date=pricing.as_of()),
                 "input": tr("Input"), "output": tr("Output"), "cacheRead": tr("Cache read"),
                 "cacheWrite": tr("Cache write")},
        "version": __version__,
        "language": language(),
        "generatedAt": datetime.fromtimestamp(now).isoformat(timespec="seconds"),
        "tooltip": fmt.summary(snaps, now),
        "labels": {"title": tr("QuotaRing"), "refresh": tr("Refresh now"), "settings": tr("Settings")},
    }
