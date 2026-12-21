"""Offscreen smoke tests for the QML popup: every state renders without QML errors."""

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtWidgets = pytest.importorskip("PySide6.QtWidgets")
pytest.importorskip("PySide6.QtQuick")

from PySide6.QtCore import QMetaObject, QObject, QtMsgType, qInstallMessageHandler  # noqa: E402

from quotaring import viewmodel  # noqa: E402
from quotaring.aggregate import aggregate  # noqa: E402
from quotaring.model import LocalUsage, ProviderSnapshot, Quota, QuotaWindow, State, Tokens, UsageEvent  # noqa: E402
from quotaring.ui import theme  # noqa: E402
from quotaring.ui.popup import Backend, Popup  # noqa: E402

NOW = time.time()


@pytest.fixture(scope="module")
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def qml_errors():
    """QML warnings (binding errors, type errors) collected while the test runs."""
    errors = []

    def handler(kind, _ctx, msg):
        if kind != QtMsgType.QtDebugMsg and ("qml" in msg.lower() or "file:" in msg):
            errors.append(msg)
    previous = qInstallMessageHandler(handler)
    yield errors
    qInstallMessageHandler(previous)


def snap(local_state, quota_state, windows=True):
    periods = aggregate([UsageEvent(NOW - 60, "model-a", Tokens(input=1234, output=56))], NOW)
    loc = LocalUsage(local_state, periods if local_state in (State.OK, State.STALE) else [],
                     detail="why", updated_at=NOW - 30, files=3,
                     daily=[["2026-10-%02d" % d, d * 1000] for d in range(15, 29)])
    q = Quota(quota_state,
              [QuotaWindow("five_hour", "5-hour session", 42.0, NOW + 3600, 300),
               QuotaWindow("seven_day", "Weekly", 95.0, NOW - 5, 10080)] if windows else [],
              plan="Pro", detail="because", extra={"weekly_breakdown": [{"key": "chat", "label": "Chats", "percent": 3}]},
              updated_at=NOW - 30)
    return ProviderSnapshot("claude", "Claude Code", loc, q)


def settle(app, n=20):
    for _ in range(n):
        app.processEvents()


def popup_for(settings, palette=theme.DARK, docked=False):
    backend = Backend(settings, palette)
    return backend, Popup(backend, docked=docked)


@pytest.mark.parametrize("remaining", [True, False])
@pytest.mark.parametrize("palette", [theme.LIGHT, theme.DARK])
def test_all_states_render(app, settings, qml_errors, remaining, palette):
    settings.show_remaining = remaining
    backend, popup = popup_for(settings, palette)
    popup.show()
    for ls in State:
        for qs in State:
            backend.set_view(viewmodel.widget_view([snap(ls, qs, windows=qs in (State.OK, State.STALE))], NOW))
            settle(app, 2)
    assert not popup.window.grabWindow().isNull()
    assert qml_errors == []


def test_tray_help_banner_copies_its_command_and_can_be_hidden(app, settings, qml_errors):
    from PySide6.QtCore import QObject
    from PySide6.QtGui import QGuiApplication
    backend, popup = popup_for(settings)
    popup.show()
    bar = popup.window.findChild(QObject, "trayBar")
    settle(app)
    assert not bar.property("visible")
    hidden = []
    backend.trayHelpHidden.connect(lambda: hidden.append(True))
    backend.set_tray_help({"text": "t", "command": "curl x | sh", "copy": "Copy", "copied": "Copied", "hide": "Hide"})
    settle(app)
    assert bar.property("visible")
    backend.copyTrayCommand()
    assert QGuiApplication.clipboard().text() == "curl x | sh"
    backend.hideTrayHelp()
    settle(app)
    assert not bar.property("visible") and hidden == [True]
    assert qml_errors == []


@pytest.mark.parametrize("desktop,tray,missing", [
    ("ubuntu:GNOME", False, True),
    ("GNOME", True, False),  # the extension is working
    ("KDE", False, False),  # not an extension's fault
])
def test_tray_extension_is_only_blamed_on_gnome(monkeypatch, desktop, tray, missing):
    from quotaring import traysetup
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    assert traysetup.extension_missing(tray) is missing


@pytest.mark.parametrize("found,fetch", [({"curl", "wget"}, "curl -fsSL"), ({"wget"}, "wget -qO-"), (set(), "curl -fsSL")])
def test_tray_command_uses_what_is_there(monkeypatch, found, fetch):
    from quotaring import traysetup
    monkeypatch.setattr(traysetup.shutil, "which", lambda n: n if n in found else None)
    assert traysetup.command().startswith(fetch + " ")
    assert traysetup.command().endswith("| QUOTARING_TRAY_ONLY=1 sh")


def test_token_strip_per_provider(app, settings, qml_errors):
    from PySide6.QtCore import QObject
    codex = snap(State.OK, State.OK)
    codex.provider_id, codex.name = "codex", "Codex"
    view = viewmodel.widget_view([snap(State.OK, State.OK), codex], NOW)
    assert [g["key"] for g in view["tokens"]["groups"]] == ["all", "claude", "codex"]
    backend, popup = popup_for(settings)
    popup.show()
    backend.set_view(view)
    content = popup.window.findChild(QObject, "popupContent")
    for group in ("codex", "gone", "all"):  # an unknown group falls back to all providers
        content.setProperty("tokGroup", group)
        settle(app, 2)
    assert qml_errors == []


def test_no_data_yet_renders(app, settings, qml_errors):
    _backend, popup = popup_for(settings)
    popup.show()
    settle(app)
    assert qml_errors == []


def test_prefs_round_trip(app, settings):
    backend, _popup = popup_for(settings)
    saved = []
    backend.prefsSaved.connect(lambda: saved.append(True))
    backend.setPref("showRemaining", False)
    backend.setPref("window", {"x": 1})  # unknown keys are ignored
    assert settings.show_remaining is False
    assert backend.prefs == {"showRemaining": False, "ringFocus": "auto", "pinned": {}, "trayProvider": "", "trayLabel": "", "order": []}
    assert len(saved) == 1


def test_toggle_and_reopen_guard(app, settings):
    _backend, popup = popup_for(settings, docked=True)
    popup.toggle()
    assert popup.is_visible()
    popup.toggle()
    assert not popup.is_visible()
    popup.toggle()  # the click that took focus away from the popup: must not reopen it
    assert not popup.is_visible()
    popup._hidden_at -= 1
    popup.toggle()
    assert popup.is_visible()


def test_focus_loss_right_after_show_keeps_popup(app, settings):
    _backend, popup = popup_for(settings, docked=True)
    popup.show()
    popup.focus_lost()
    assert popup.is_visible()
    popup._shown_at -= 1
    popup.focus_lost()
    assert not popup.is_visible()


def test_popup_stays_put_when_its_page_changes_size(app, settings, monkeypatch):
    """Clicks inside the popup (a chip, Details) resize it; it must not follow the pointer there."""
    from PySide6.QtCore import QPoint
    from quotaring.ui import popup as popup_mod
    screen = app.primaryScreen().availableGeometry()
    pointer = {"pos": QPoint(screen.right() - 150, screen.bottom() - 4)}  # the tray icon
    monkeypatch.setattr(popup_mod.QCursor, "pos", staticmethod(lambda: pointer["pos"]))
    _backend, popup = popup_for(settings, docked=True)
    popup.show()
    settle(app)
    where = (popup.window.x(), popup.window.y() + popup.window.height())
    for x, height in ((screen.right() - 330, 500), (screen.right() - 30, 620)):
        pointer["pos"] = QPoint(x, screen.bottom() - 300)  # inside the popup
        popup.window.setHeight(height)
        settle(app)
        assert (popup.window.x(), popup.window.y() + popup.window.height()) == where
    popup.hide()
    pointer["pos"] = QPoint(screen.left() + 300, screen.bottom() - 4)  # opened again elsewhere
    popup._hidden_at -= 1
    popup.show()
    settle(app)
    assert popup.window.x() == popup_mod.centered_left(screen.left() + 300, popup.window.width(),
                                                       screen.x(), screen.width())


def test_popup_opened_without_a_click_goes_by_the_tray(app, settings, monkeypatch):
    """At start (right after install) the pointer is anywhere: the popup opens by the given tray point."""
    from PySide6.QtCore import QPoint
    from quotaring.ui import popup as popup_mod
    screen = app.primaryScreen().availableGeometry()
    monkeypatch.setattr(popup_mod.QCursor, "pos", staticmethod(lambda: screen.center()))
    _backend, popup = popup_for(settings, docked=True)
    tray = QPoint(screen.right() - 150, screen.bottom())
    popup.show(tray)
    settle(app)
    assert popup.window.x() == popup_mod.centered_left(tray.x(), popup.window.width(), screen.x(), screen.width())
    popup.window.setHeight(popup.window.height() + 80)  # a page change keeps to the tray, not the pointer
    settle(app)
    assert popup.window.x() == popup_mod.centered_left(tray.x(), popup.window.width(), screen.x(), screen.width())
    popup.hide()


@pytest.mark.parametrize("panel", ["bottom", "top"])
def test_popup_keeps_its_place_on_every_screen(app, settings, qml_errors, monkeypatch, panel):
    """Every page, chip, period, settings state, the update banner and new data: the popup keeps
    its side and its edge by the panel, and never leaves the screen."""
    from PySide6.QtCore import QPoint
    from quotaring.ui import popup as popup_mod
    from quotaring.ui import settings_form
    monkeypatch.setattr(popup_mod, "panel_at_top", lambda _screen: panel == "top")
    screen = app.primaryScreen().availableGeometry()
    pointer = {"pos": QPoint(screen.right() - 120, screen.bottom() - 4 if panel == "bottom" else screen.top() + 4)}
    monkeypatch.setattr(popup_mod.QCursor, "pos", staticmethod(lambda: pointer["pos"]))
    codex = snap(State.OK, State.OK)
    codex.provider_id, codex.name = "codex", "Codex"
    snaps = [snap(State.OK, State.OK), codex]
    backend, popup = popup_for(settings, docked=True)
    backend.set_view(viewmodel.widget_view(snaps, NOW))
    backend.set_settings_form(settings_form.form(settings, True))
    popup.show()
    settle(app)
    content, win = popup.content(), popup.window

    def edge():  # the side by the panel stays put
        return win.y() + win.height() if panel == "bottom" else win.y()

    where, heights = (win.x(), edge()), set()

    def check(step):
        time.sleep(0.02)
        settle(app, 6)
        pointer["pos"] = QPoint(win.x() + 30 + len(heights) * 37 % 340, win.y() + 40)  # clicks land inside
        settle(app, 2)
        heights.add(win.height())
        assert (win.x(), edge()) == where, step
        assert screen.top() <= win.y() and win.y() + win.height() <= screen.bottom() + 1, step

    check("limits")
    backend.set_update({"text": "QuotaRing 9.9 is available", "action": "Update", "busy": False})
    check("update banner")
    backend.set_update({})
    check("banner gone")
    content.setProperty("page", "tokens")
    check("tokens")
    for group in ("claude", "codex", "all"):
        for period in ("today", "5h", "7d", "30d", "all"):
            content.setProperty("tokGroup", group)
            content.setProperty("tokPeriod", period)
            check(f"tokens {group} {period}")
    content.setProperty("page", "settings")
    check("settings")
    for enabled in (False, True):  # the notification section folds away when it is off
        settings.notify_enabled = enabled
        backend.set_settings_form(settings_form.form(settings, True))
        check(f"notifications {enabled}")
    content.setProperty("page", "limits")
    check("back to limits")
    backend.set_view(viewmodel.widget_view(snaps[:1], NOW))  # a provider went away: fewer cards
    check("one card")
    backend.set_view(viewmodel.widget_view([], NOW))
    check("no data")
    assert len(heights) > 2  # the pages really had different heights
    assert qml_errors == []


def test_ring_icon_draws(app):
    from quotaring.app import make_ring_icon
    for ring in (viewmodel.ring([snap(State.OK, State.OK)], NOW),
                 {"available": True, "used": 100, "remaining": 0, "level": "bad", "limited": True}):
        icon = make_ring_icon(ring, True, theme.DARK)
        assert not icon.pixmap(22, 22).isNull()


def test_popup_centres_on_click_inside_screen():
    from quotaring.ui.popup import MARGIN, centered_left
    assert centered_left(800, 400, 0, 1536) == 600
    assert centered_left(1500, 400, 0, 1536) == 1536 - 400 - MARGIN  # near the right edge
    assert centered_left(10, 400, 0, 1536) == MARGIN
    assert centered_left(2000, 400, 1536, 1920) == 1800  # second screen


def test_tray_tooltip_shows_what_is_left():
    limits = viewmodel.limits_view([snap(State.OK, State.OK)], NOW)
    tip = viewmodel.limits_tooltip(limits)
    assert tip.startswith("Claude: 5 hours 58% left")
    assert "used" in viewmodel.limits_tooltip(limits, remaining=False)
    none = viewmodel.limits_view([snap(State.OK, State.NOT_AUTHENTICATED, windows=False)], NOW)
    assert viewmodel.limits_tooltip(none) == "Claude: Not signed in · run claude login"


def test_settings_page_renders_and_saves(app, settings, qml_errors):
    from quotaring.ui import settings_form
    backend, popup = popup_for(settings)
    backend.set_settings_form(settings_form.form(settings, True))
    saved = []
    backend.settingsSaved.connect(lambda values: saved.append(values))
    popup.open_settings()
    settle(app)
    win = popup.window.findChild(QObject, "settingsPage")
    assert win.isVisible() and not popup.window.grabWindow().isNull()
    draft = win.property("draft").toVariant()
    assert draft["theme"] == settings.theme  # the draft starts from the current settings
    # Toggling notifications from the tray menu while Settings is open updates the open draft too.
    settings.notify_enabled = False
    backend.set_settings_form(settings_form.form(settings, True))
    settle(app)
    draft = win.property("draft").toVariant()
    assert draft["notify_enabled"] is False
    backend.saveSettings(dict(draft, theme="dark", enabled_codex=False))
    assert saved and saved[0]["theme"] == "dark" and saved[0]["enabled_codex"] is False
    assert saved[0]["notify_enabled"] is False
    assert qml_errors == []


def test_settings_page_adds_a_custom_level(app, settings, qml_errors):
    from quotaring.ui import settings_form
    settings.notify_levels = [85, 90]  # 85 is not a suggested level: it gets its own chip
    backend, popup = popup_for(settings)
    backend.set_settings_form(settings_form.form(settings, True))
    popup.open_settings()
    settle(app)
    win = popup.window.findChild(QObject, "settingsPage")
    sec = win.findChild(QObject, "notifySection")
    assert [int(n) for n in sec.property("levelChips").toVariant()] == [50, 75, 80, 85, 90, 95]
    custom = win.findChild(QObject, "customLevel")
    QMetaObject.invokeMethod(custom, "start")
    settle(app)
    field = win.findChild(QObject, "customLevelInput")
    assert custom.property("editing") and field.property("focus")  # active focus needs an active window (not on CI)
    field.setProperty("text", "42")
    QMetaObject.invokeMethod(custom, "commit")
    settle(app)
    assert win.property("draft").toVariant()["notify_levels"] == [42, 85, 90]
    assert not custom.property("editing")
    assert [int(n) for n in sec.property("levelChips").toVariant()] == [42, 50, 75, 80, 85, 90, 95]
    assert qml_errors == []


def test_settings_form_round_trip(settings):
    from quotaring.ui import settings_form
    f = settings_form.form(settings, autostart_supported=False)
    assert f["values"]["quota_antigravity"] is True and f["autostartSupported"] is False
    assert f["text"]["locale"] == "en"  # section titles upper-case as English even on a Turkish system
    values = dict(f["values"], local_refresh_seconds="5", theme="dark", quota_codex=False,
                  quota_antigravity=False, claude_command="  ", unknown=1)
    settings_form.apply(settings, values)
    assert settings.local_refresh_seconds == 15  # clamped
    assert settings.theme == "dark" and settings.quota_enabled["codex"] is False
    assert settings.quota_enabled["antigravity"] is False
    assert settings.claude_command == "claude"
    assert f["values"]["notify_levels"] == [90] and f["values"]["notify_codex"] is True
    settings_form.apply(settings, {"notify_levels": [95, 50, 50, 300], "notify_codex": False,
                                   "notify_enabled": False, "notify_reset": True})
    assert settings.notify_levels == [50, 95] and settings.notify_providers["codex"] is False
    assert settings.notify_enabled is False and settings.notify_reset is True


def test_old_notify_threshold_is_migrated(tmp_path):
    import json
    from quotaring import settings as settings_mod
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"notify_threshold": 0}))
    assert settings_mod.load(p).notify_enabled is False
    p.write_text(json.dumps({"notify_threshold": 80, "card_order": ["codex"]}))
    s = settings_mod.load(p)
    assert s.notify_enabled and s.notify_levels == [80] and s.card_order == ["codex"]
    settings_mod.save(s, p)
    assert settings_mod.load(p).notify_levels == [80]


def test_pin_keeps_a_limit_on_the_ring(app, settings, qml_errors):
    backend, popup = popup_for(settings)
    saved = []
    backend.prefsSaved.connect(lambda: saved.append(True))
    backend.pin("antigravity", "Claude Sonnet 5.5")
    assert settings.pinned == {"antigravity": "Claude Sonnet 5.5"}
    assert backend.prefs["pinned"] == {"antigravity": "Claude Sonnet 5.5"}
    backend.pin("antigravity", "Claude Sonnet 5.5")  # same row again: released
    assert settings.pinned == {} and len(saved) == 2
    # A card with more limits than rings renders with and without a pin.
    windows = [QuotaWindow(f"a:{i}", name, used, NOW + 3600)
               for i, (name, used) in enumerate((("Gemini 3.8 Flash", 20.0), ("Claude Opus 5.5", 85.0),
                                                 ("Claude Sonnet 5.5", 40.0), ("GPT-OSS 120B", 0.0)))]
    ag = ProviderSnapshot("antigravity", "Antigravity", LocalUsage(State.NOT_INSTALLED),
                          Quota(State.OK, windows, plan="Google AI Pro", updated_at=NOW))
    popup.show()
    backend.set_view(viewmodel.widget_view([ag], NOW))
    settle(app)
    backend.pin("antigravity", "GPT-OSS 120B")
    settle(app)
    assert qml_errors == []


def test_pinned_setting_is_cleaned(tmp_path):
    import json
    from quotaring import settings as settings_mod
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"pinned": {"antigravity": "GPT-OSS 120B", "bard": "x", "codex": 3}}))
    assert settings_mod.load(p).pinned == {"antigravity": "GPT-OSS 120B"}


def test_accent_colours():
    from quotaring.settings import Settings
    for name, (light, dark) in theme.ACCENTS.items():
        assert theme.with_accent(theme.LIGHT, name).accent == light
        assert theme.with_accent(theme.DARK, name).accent == dark
    amber = theme.with_accent(theme.DARK, "amber")
    assert amber.warn not in (theme.DARK.warn, amber.accent)  # "limit near" stays distinguishable
    assert theme.with_accent(theme.LIGHT, "bogus").accent == theme.ACCENTS["slate"][0]
    assert Settings(accent="bogus").clamp().accent == "slate"


def test_accent_setting_round_trip(app, settings):
    from quotaring.app import make_icon
    from quotaring.ui import settings_form
    settings_form.apply(settings, {"accent": "amber"})
    assert settings.accent == "amber"
    assert settings_form.form(settings, False)["values"]["accent"] == "amber"
    assert not make_icon(settings.accent).pixmap(32, 32).isNull()


def test_settings_apply_without_save(app, settings, qml_errors):
    from PySide6.QtCore import Q_ARG, QMetaObject
    from quotaring.ui import settings_form
    backend, popup = popup_for(settings)
    backend.set_settings_form(settings_form.form(settings, True))
    saved = []
    backend.settingsSaved.connect(lambda values: saved.append(values))
    popup.open_settings()
    settle(app)
    win = popup.window.findChild(QObject, "settingsPage")

    def change(key, value, typed=False):
        QMetaObject.invokeMethod(win, "set", Q_ARG("QVariant", key), Q_ARG("QVariant", value),
                                 Q_ARG("QVariant", typed))

    change("theme", "dark")
    deadline = time.time() + 2
    while not saved and time.time() < deadline:
        settle(app, 1)
        time.sleep(0.02)
    assert saved and saved[-1]["theme"] == "dark"  # applied without a Save button
    change("claude_command", "/opt/claude", typed=True)
    popup.content().setProperty("page", "limits")  # leaving applies a typed value still waiting for a pause
    settle(app)
    assert saved[-1]["claude_command"] == "/opt/claude"
    assert qml_errors == []


def test_card_order_is_saved_and_cleaned(app, settings, tmp_path):
    import json
    from quotaring import settings as settings_mod
    backend, _popup = popup_for(settings)
    saved = []
    backend.prefsSaved.connect(lambda: saved.append(1))
    backend.setCardOrder(["antigravity", "claude", "bard", "claude"])
    assert settings.card_order == ["antigravity", "claude"] and backend.prefs["order"] == ["antigravity", "claude"]
    assert saved == [1]
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"card_order": "codex"}))
    assert settings_mod.load(p).card_order == []


def test_cards_reorder_by_dragging(app, settings, qml_errors):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    backend, popup = popup_for(settings)
    popup.show()
    snaps = []
    for pid, name in (("claude", "Claude Code"), ("codex", "Codex"), ("antigravity", "Antigravity")):
        s = snap(State.OK, State.OK)
        snaps.append(ProviderSnapshot(pid, name, s.local, s.quota))
    backend.set_view(viewmodel.widget_view(snaps, NOW))
    settle(app)
    w = popup.window

    def walk(item):
        yield item
        for c in item.childItems():
            yield from walk(c)

    def cards():  # slot -> card
        return {c.property("slot"): c for c in walk(w.contentItem()) if c.objectName() == "providerCard"}

    def at(item, fx, fy):
        p = item.mapToScene(item.boundingRect().topLeft())
        return QPoint(int(p.x() + item.width() * fx), int(p.y() + item.height() * fy))

    def wait(ms):
        end = time.time() + ms / 1000
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)

    def drag(card, onto, hold_ms=0, click_first=False):
        start, target = at(card, 0.3, 0.9), at(onto, 0.5, 0.5)  # from a row: rows have handlers too
        if click_first:  # touchpad-style double tap and drag
            QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, start)
            wait(30)
        QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, start)
        wait(hold_ms or 10)
        assert card.property("dragging") is False  # nothing moves before the pointer does
        for i in range(1, 9):
            QTest.mouseMove(w, target * i / 8 + start * (8 - i) / 8)
            wait(15)
        assert card.property("dragging") is True
        QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, target)
        wait(50)
        assert card.property("dragging") is False

    # A plain click moves nothing.
    QTest.mouseClick(w, Qt.LeftButton, Qt.NoModifier, at(cards()[0], 0.03, 0.02))
    wait(50)
    assert settings.card_order == []
    drag(cards()[0], cards()[2], hold_ms=700)  # press, hold, drag
    assert settings.card_order == ["codex", "antigravity", "claude"]
    assert settings.pinned == {}  # dragging from a row is not a click on it
    drag(cards()[2], cards()[0])  # press and drag right away
    assert settings.card_order == ["claude", "codex", "antigravity"]
    drag(cards()[1], cards()[0], click_first=True)
    assert settings.card_order[0] == "codex"
    assert {s: c.property("slot") for s, c in cards().items()} == {0: 0, 1: 1, 2: 2}
    assert qml_errors == []


def test_tray_spot_is_remembered_for_its_screen(app):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QGuiApplication

    from quotaring.ui.popup import load_tray_spot, save_tray_spot

    assert load_tray_spot() is None
    screen = QGuiApplication.primaryScreen().geometry()
    save_tray_spot(screen.x() + 500, screen)
    assert load_tray_spot() == (screen.x() + 500, screen)
    # Another monitor setup: the saved spot no longer applies.
    save_tray_spot(10, QRect(screen.x(), screen.y(), screen.width() + 1, screen.height()))
    assert load_tray_spot() is None


def test_tray_choice_is_saved_and_toggles(app, settings):
    backend, _popup = popup_for(settings)
    backend.setTray("antigravity", "Gemini 3.8 Flash")
    assert (settings.tray_provider, settings.tray_label) == ("antigravity", "Gemini 3.8 Flash")
    assert backend.prefs["trayLabel"] == "Gemini 3.8 Flash"
    backend.setTray("antigravity", "")  # the card itself: any of its limits, not that model
    assert (settings.tray_provider, settings.tray_label) == ("antigravity", "")
    backend.setTray("antigravity", "")  # again: released
    assert (settings.tray_provider, settings.tray_label) == ("", "")


@pytest.mark.parametrize("desktop, system_dark, expected", [
    ("ubuntu:GNOME", False, True),  # GNOME's top bar stays dark in the light theme too
    ("GNOME", False, True),
    ("ubuntu:GNOME", True, True),
    ("KDE", False, False),  # Plasma's panel follows the theme
    ("KDE", True, True),
    ("", False, False),
])
def test_tray_ring_is_drawn_for_the_panel_it_sits_on(monkeypatch, desktop, system_dark, expected):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    monkeypatch.setattr(theme, "system_is_dark", lambda: system_dark)
    assert theme.panel_is_dark() is expected


def test_legacy_model_pin_and_tray_unpin_on_first_click_and_survive_pool_shrink(app, settings, qml_errors):
    windows = [QuotaWindow("g5", "5-hour session · Gemini", 10.0, NOW + 3600, 300),
               QuotaWindow("gw", "Weekly · Gemini", 20.0, NOW + 5 * 86400, 10080),
               QuotaWindow("p5", "5-hour session · Claude and GPT", 5.0, NOW + 3600, 300),
               QuotaWindow("pw", "Weekly · Claude and GPT", 30.0, NOW + 5 * 86400, 10080)]
    q_two = Quota(State.OK, windows, plan="Google AI Pro", extra={"models": [
        {"name": "Gemini Neon", "windows": ["g5", "gw"]},
        {"name": "Claude Opus 5.5", "windows": ["p5", "pw"]},
        {"name": "Claude Sonnet 5.5", "windows": ["p5", "pw"]},
    ]})
    ag_two = ProviderSnapshot("antigravity", "Antigravity", LocalUsage(State.NOT_INSTALLED), q_two)
    settings.pinned["antigravity"] = "Claude Sonnet 5.5"  # legacy model-name pin
    settings.tray_provider, settings.tray_label = "antigravity", "Claude Sonnet 5.5"
    backend, popup = popup_for(settings)
    popup.show()
    view = viewmodel.widget_view([ag_two], NOW, settings.tray_provider, settings.pinned, settings.tray_label)
    backend.set_view(view)
    settle(app)
    pool_key = view["limits"][0]["windows"][1]["key"]
    assert pool_key == "group:Claude and GPT|Claude Opus 5.5|Claude Sonnet 5.5"
    # Clicking the already-pinned/selected pool with its canonical key unpins/unsets on the FIRST click.
    backend.pin("antigravity", pool_key)
    assert settings.pinned == {}
    backend.setTray("antigravity", pool_key)
    assert (settings.tray_provider, settings.tray_label) == ("", "")
    # Re-pinning saves the stable key, which still matches if the pool shrinks to a single model.
    backend.pin("antigravity", pool_key)
    assert settings.pinned == {"antigravity": pool_key}
    q_one = Quota(State.OK, windows, plan="Google AI Pro", extra={"models": [
        {"name": "Gemini Neon", "windows": ["g5", "gw"]},
        {"name": "Claude Opus 5.5", "windows": ["p5", "pw"]},
    ]})
    ag_one = ProviderSnapshot("antigravity", "Antigravity", LocalUsage(State.NOT_INSTALLED), q_one)
    v_one = viewmodel.widget_view([ag_one], NOW, "antigravity", settings.pinned)
    assert v_one["ring"]["remaining"] == 70  # matched the pool (70% left), not Gemini (80% left)
    assert qml_errors == []


def test_dragged_card_destruction_clears_drag_without_saving_or_binding_loop(app, settings, qml_errors):
    backend, popup = popup_for(settings)
    popup.show()
    s1 = snap(State.OK, State.OK)
    s2 = ProviderSnapshot("codex", "Codex", s1.local, s1.quota)
    backend.set_view(viewmodel.widget_view([s1, s2], NOW))
    settle(app)
    content = popup.content()

    def walk(item):
        yield item
        for c in item.childItems():
            yield from walk(c)

    card = next(c for c in walk(popup.window.contentItem()) if c.objectName() == "providerCard")
    content.setProperty("dragOrder", ["codex", "claude"])
    card.setProperty("dragging", True)
    # View refreshes and destroys cards mid-drag: must clear dragOrder without saving or QML binding loop.
    backend.set_view(viewmodel.widget_view([], NOW))
    settle(app)
    assert settings.card_order == []
    assert content.property("dragOrder") is None
    assert qml_errors == []


def _items(item):
    yield item
    for c in item.childItems():
        yield from _items(c)


def _named(popup, name):
    return [i for i in _items(popup.window.contentItem()) if i.objectName() == name and i.isVisible()]


@pytest.mark.parametrize("lang,limited_text", [("tr", "Doldu"), ("en", "Reached")])
@pytest.mark.parametrize("limited", [True, False])
@pytest.mark.parametrize("remaining", [True, False])
def test_limit_bars_and_ring_text_fit(app, settings, qml_errors, lang, limited_text, limited, remaining):
    """A row's bar is as long as its value, and the text inside two rings clears the inner one."""
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QFontMetricsF, QGuiApplication
    from quotaring import i18n
    settings.show_remaining = remaining
    i18n.set_language(lang)
    try:
        q = Quota(State.OK, [QuotaWindow("five_hour", "5-hour session", 100.0 if limited else 80.0, NOW + 600, 300,
                                         limited=limited),
                             QuotaWindow("seven_day", "Weekly", 45.0, NOW + 86400, 10080)], plan="Pro")
        backend, popup = popup_for(settings)
        popup.show()
        backend.set_view(viewmodel.widget_view(
            [ProviderSnapshot("claude", "Claude Code", LocalUsage(State.NOT_INSTALLED), q)], NOW))
        end = time.monotonic() + 0.4  # the bars grow for 260 ms
        while time.monotonic() < end:
            settle(app, 1)
            time.sleep(0.005)
        used = [100 if limited else 80, 45]
        bars = [t.childItems()[0].width() / t.width() * 100 for t in _named(popup, "limitTrack")]
        assert bars == pytest.approx([100 - u for u in used] if remaining else used, abs=1)

        text, = _named(popup, "ringSubText")
        gauge = text.parentItem().parentItem()
        assert gauge.property("dual") is True
        if limited:
            assert text.property("text") == limited_text
        assert qml_errors == []
        metrics = QFontMetricsF(QGuiApplication.font())
        if metrics.horizontalAdvance("i") == metrics.horizontalAdvance("W"):
            return  # no fonts (offscreen Qt on Windows): every glyph is a wide box, widths mean nothing
        assert text.property("truncated") is False
        # The text's lower corners, from the ring's centre, stay inside the inner stroke.
        middle = text.mapToItem(gauge, QPointF(text.width() / 2, text.property("baselineOffset")))
        reach = ((text.property("contentWidth") / 2) ** 2 + (middle.y() - gauge.height() / 2) ** 2) ** 0.5
        assert reach <= gauge.property("innerRadius") - gauge.property("lw") / 2
        assert qml_errors == []
    finally:
        i18n.set_language("en")


def test_pool_pin_highlights_and_toggles_in_the_ide_cache(app, settings, qml_errors):
    """Antigravity closed: the cache has one row per model; the pool's pin shows on its first one."""
    settings.pinned["antigravity"] = "group:Claude and GPT|Claude Opus 5.5|Claude Sonnet 5.5"
    q = Quota(State.OK, [QuotaWindow(f"antigravity:{n}", n, u, NOW + 3600)
                         for n, u in (("Gemini Neon", 50.0), ("Claude Opus 5.5", 5.0), ("Claude Sonnet 5.5", 5.0))])
    backend, popup = popup_for(settings)
    popup.show()
    backend.set_view(viewmodel.widget_view(
        [ProviderSnapshot("antigravity", "Antigravity", LocalUsage(State.NOT_INSTALLED), q)], NOW))
    settle(app)
    card, = _named(popup, "providerCard")
    assert card.property("pinnedIndex") == 1
    backend.pin("antigravity", "antigravity:Claude Sonnet 5.5")  # another row: moves the pin
    settle(app)
    assert settings.pinned == {"antigravity": "antigravity:Claude Sonnet 5.5"} and card.property("pinnedIndex") == 2
    settings.pinned["antigravity"] = "group:Claude and GPT|Claude Opus 5.5|Claude Sonnet 5.5"
    backend.pin("antigravity", "antigravity:Claude Opus 5.5")  # the highlighted row: releases it
    assert settings.pinned == {} and qml_errors == []
