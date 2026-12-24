import json
import sys
import time
from datetime import datetime

import pytest

from quotaring import autostart, settings as settings_mod, traypin
from quotaring.aggregate import aggregate, period_starts
from quotaring.model import ProviderSnapshot, LocalUsage, Quota, QuotaWindow, State, Tokens, UsageEvent
from quotaring.ui import format as fmt

NOW = time.time()


def ev(ts, model="m", n=1):
    return UsageEvent(ts, model, Tokens(input=n))


def test_aggregate_periods():
    midnight = period_starts(NOW)["today"]
    events = [ev(NOW - 10), ev(midnight - 1), ev(NOW - 6 * 86400), ev(NOW - 29 * 86400),
              ev(NOW - 40 * 86400), ev(None), ev(NOW + 3600)]
    p = {x.key: x for x in aggregate(events, NOW)}
    assert p["today"].events == (1 if NOW - 10 >= midnight else 0)
    assert p["7d"].events == 3
    assert p["30d"].events == 4
    assert p["all"].events == 7  # includes undated and out-of-range events
    assert p["5h"].events == (2 if NOW - (midnight - 1) <= 5 * 3600 else 1)


def test_tokens_total_excludes_reasoning_double_count():
    t = Tokens(input=1, output=10, cache_read=100, cache_write=1000, reasoning=7)
    assert t.total == 1111


def test_snapshot_roundtrip():
    s = ProviderSnapshot("x", "X", LocalUsage(State.OK, aggregate([ev(NOW)], NOW)),
                         Quota(State.OK, [QuotaWindow("a", "A", 3.0, NOW, 300)], extra={"k": 1}))
    s2 = ProviderSnapshot.from_dict(json.loads(json.dumps(s.to_dict())))
    assert s2 == s


def test_settings_defaults_roundtrip_and_validation(tmp_path):
    path = tmp_path / "s.json"
    s = settings_mod.load(path)
    assert s.local_refresh_seconds == 60 and s.start_at_login is False
    s.theme = "dark"
    s.quota_enabled["codex"] = False
    settings_mod.save(s, path)
    s2 = settings_mod.load(path)
    assert s2.theme == "dark" and s2.quota_enabled["codex"] is False and s2.quota_enabled["claude"] is True
    path.write_text(json.dumps({"local_refresh_seconds": 1, "theme": "neon", "show_remaining": "x",
                                "unknown": 5}))
    s3 = settings_mod.load(path)
    assert s3.local_refresh_seconds == 15 and s3.theme == "system" and s3.show_remaining is True
    path.write_text("[1,2,3]")
    assert settings_mod.load(path).theme == "system"
    path.write_text("{corrupt")
    assert settings_mod.load(path).theme == "system"


def test_settings_default_location_is_platform_config_dir(isolated_dirs):
    settings_mod.save(settings_mod.Settings())
    if sys.platform.startswith("linux"):
        assert (isolated_dirs / "config" / "quotaring" / "settings.json").exists()


def test_format_helpers():
    assert fmt.tokens(999) == "999"
    assert fmt.tokens(1500) == "1.5K"
    assert fmt.tokens(2_340_000) == "2.3M"
    assert fmt.tokens(123_000_000) == "123M"
    assert fmt.duration(3 * 3600 + 120) == "3h 2m"
    assert fmt.duration(2 * 86400 + 3600) == "2d 1h"
    assert fmt.resets(None, NOW) == "reset time unknown"
    assert "awaiting refresh" in fmt.resets(NOW - 1, NOW)
    assert fmt.resets(NOW + 600, NOW) == "resets in 10m"
    assert fmt.age(NOW - 5, NOW) == "just now"
    assert fmt.updated(None, NOW) == "not updated yet"


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="XDG autostart is Linux only")
def test_autostart_desktop_file(isolated_dirs):
    assert not autostart.is_enabled()
    autostart.set_enabled(True)
    f = isolated_dirs / "config" / "autostart" / "quotaring.desktop"
    text = f.read_text()
    assert "Exec=" in text and "-m quotaring" in text and "Type=Application" in text
    assert autostart.is_enabled()
    autostart.set_enabled(False)
    assert not f.exists()
    autostart.set_enabled(False)  # idempotent


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="XDG autostart is Linux only")
def test_autostart_icon_uses_quotaring_only_when_installed(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "sys"))
    assert "Icon=utilities-system-monitor" in autostart.desktop_entry(["quotaring"], None)
    icon = tmp_path / "data" / "icons" / "hicolor" / "64x64" / "apps" / "quotaring.png"
    icon.parent.mkdir(parents=True)
    icon.write_bytes(b"")
    assert "Icon=quotaring" in autostart.desktop_entry(["quotaring"], None)


def test_autostart_starts_the_appimage_not_its_mount(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/tmp/.mount_quotaXYZ/usr/bin/quotaring")
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert autostart.launch_command() == ["/tmp/.mount_quotaXYZ/usr/bin/quotaring"]
    monkeypatch.setenv("APPIMAGE", "/home/u/Apps/quotaring.AppImage")
    assert autostart.launch_command() == ["/home/u/Apps/quotaring.AppImage"]


def test_today_period_start_is_local_midnight():
    start = datetime.fromtimestamp(period_starts(NOW)["today"])
    assert (start.hour, start.minute, start.second) == (0, 0, 0)


def test_daily_totals():
    from quotaring.aggregate import daily_totals
    days = daily_totals([ev(NOW - 60, n=5), ev(NOW - 86400, n=7), ev(None, n=100),
                         ev(NOW - 40 * 86400, n=9), ev(NOW + 7200, n=11)], NOW, days=14)
    assert len(days) == 14
    assert days[-1][0] == datetime.fromtimestamp(NOW).date().isoformat()
    assert sum(d[1] for d in days) == 12  # undated, too old and future events excluded


def test_local_usage_daily_roundtrip_and_bad_rows():
    loc = LocalUsage(State.OK, daily=[["2026-10-27", 5], ["2026-10-28", 9]])
    assert LocalUsage.from_dict(json.loads(json.dumps(loc.to_dict()))).daily == loc.daily
    raw = loc.to_dict()
    raw["daily"] = [["2026-10-28", 3], "junk", [1]]
    assert LocalUsage.from_dict(raw).daily == [["2026-10-28", 3]]


def test_tray_summary_only_reports_provider_quota():
    from quotaring.aggregate import aggregate
    ok = ProviderSnapshot("claude", "Claude Code",
                          LocalUsage(State.OK, aggregate([ev(NOW - 10, n=2500)], NOW)),
                          Quota(State.OK, [QuotaWindow("five_hour", "5-hour session", 24.0),
                                           QuotaWindow("seven_day", "Weekly", 84.0)]))
    ag = ProviderSnapshot("antigravity", "Antigravity",
                          LocalUsage(State.OK, aggregate([], NOW)), Quota(State.UNAVAILABLE))
    cx = ProviderSnapshot("codex", "Codex", LocalUsage(State.NOT_INSTALLED), Quota(State.NOT_INSTALLED))
    text = fmt.summary([ok, ag, cx], NOW)
    lines = text.splitlines()
    assert lines[0].startswith("Claude Code: 5-hour 24% · Weekly 84%")
    assert "%" not in lines[1]  # no quota invented for Antigravity
    assert lines[2] == "Codex: Not installed"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows paths")
def test_tray_entry_matches_own_exe():
    exe = r"C:\Users\u\AppData\Local\Programs\QuotaRing\quotaring.exe"
    assert traypin.same_exe(r"c:\users\u\appdata\local\programs\quotaring\QuotaRing.exe", exe)
    assert traypin.same_exe(r"{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}\Programs\QuotaRing\quotaring.exe", exe)
    assert not traypin.same_exe(r"C:\Python\pythonw.exe", exe)
    assert not traypin.same_exe(r"C:\Other\QuotaRing\quotaring.exe", exe)


def test_software_rendering_on_linux_unless_the_user_chose_a_renderer():
    from quotaring.app import prefer_software_rendering

    def backend(platform, **env):
        prefer_software_rendering(env, platform)
        return env.get("QT_QUICK_BACKEND")

    assert backend("linux") == "software"
    assert backend("linux", QT_QUICK_BACKEND="rhi") == "rhi"
    assert backend("linux", QSG_RHI_BACKEND="vulkan") is None
    assert backend("win32") is None


def test_unused_memory_is_released_at_most_once_a_minute(monkeypatch):
    from quotaring import memory

    trims = []
    libc = type("Libc", (), {"malloc_trim": lambda self, pad: trims.append(pad)})()
    monkeypatch.setattr(memory, "_libc", lambda: libc)
    monkeypatch.setattr(memory, "_last_trim", 0.0)
    assert memory.release_unused(100.0)
    assert not memory.release_unused(159.0)
    assert memory.release_unused(160.0)
    assert len(trims) == 2


def test_memory_helpers_do_nothing_without_glibc(monkeypatch):
    from quotaring import memory

    monkeypatch.setattr(memory, "_libc", lambda: None)
    monkeypatch.setattr(memory, "_last_trim", 0.0)
    assert not memory.share_one_heap()
    assert not memory.release_unused(100.0)
