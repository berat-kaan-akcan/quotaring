# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.3.6] - 2026-12-24

### Changed
- Linux: the popup is drawn without the GPU, so its driver no longer stays in memory (about 150 MB
  resident instead of 250 MB on a laptop with NVIDIA graphics). Set `QT_QUICK_BACKEND=rhi` to draw
  with the GPU again.
- Linux: background refreshes share one heap and return freed memory to the system, which saves
  about 6 MB.

## [0.3.5] - 2026-12-21

### Changed
- Provider cards now have clearer visual identity and hierarchy: provider header, plan badge and
  tray pin at the top, subtle provider-tinted accent stripe and active-tray border, mini progress
  bars inside limit rows, and crisper dual-ring contrast (`5h` / `W` tags and inner arc clarity).
- Antigravity models that share the exact same quota bucket are now grouped into a single pool
  row (e.g. `Gemini`, `Claude and GPT`) with compact `5h` and `Weekly` sub-boxes inside, instead
  of repeating identical rows for every model in the group; full model names remain in the hover
  tooltip.
- Unused limit windows with no reset timestamp now show "Ready" instead of "reset time unknown",
  and the Tokens page hides providers with zero usage in the selected period.
- Dual rings show "Reached" ("Doldu") when a limit is full so the label always stays cleanly
  inside the inner circle.

### Fixed
- Background refreshes now update the popup as each provider finishes instead of waiting for the
  slowest CLI query to finish or time out.
- Antigravity live quota queries now tolerate `http.client.HTTPException` and unexpected JSON
  shapes, keep live windows and the last known model groups/plan when `GetUserStatus` fails
  transiently, and read the live plan name directly from `GetUserStatus`.
- `JsonLineProcess` closes `stdout` in its reader thread rather than blocking `close()` when a
  grandchild process keeps `stdout` open, preventing pipe leaks and hangs.
- Pool pins and tray selections use a stable key (`group:...`) that unpins on the first click for
  legacy saved model names and survives missing windows, pool size changes, and IDE cache
  fallback.
- Fixed outer-ring warning colours when the inner ring was tighter, row progress bars in "used"
  mode when a limit is full, drag state cleanup if cards refresh mid-drag, price download
  error/header handling, duplicate Turkish translation keys, and Linux autostart icon fallback.

## [0.3.4] - 2026-12-05

### Fixed
- Claude: after an early weekly reset (a free or promotional reset), the weekly ring stayed at
  0 % left until the old reset time, because the last "limit reached" response in the local
  log outranked the usage query. A later query that shows a new window or usage well below
  the limit now wins.
- Antigravity: newer builds pass the language server's CSRF token in its environment instead
  of its command line, so the live limits (per group, 5-hour and weekly) were never read and
  only the IDE's partial cache was shown. The token is now read from the hub process's
  environment too (Linux, macOS, Windows), and only from that process.
- Antigravity: models whose name ends in parentheses that are not a thinking level
  ("Orchestrator (Neon)", "Orchestrator (Carbon)") were merged into one row. Only thinking
  levels are cut now, including the ones the server declares for its models.
- Antigravity token usage shows each model under the name Antigravity itself uses
  ("Gemini 4 Neon", "Gemini 3.1 Pro") instead of a name guessed from its internal id, so
  new and renamed models need no update. Ids without a recorded name no longer lose unknown
  words ("gemini-4-neon" was shown as "Gemini 4").

## [0.3.3] - 2026-11-10

### Added
- Settings → Appearance: choose which limit the rings' number and the tray show: the lowest
  (as before), always the 5-hour one, or always the weekly one.

### Fixed
- Claude's card fell back to a single ring once Claude added a per-model limit
  ("Weekly · Fable"). Rings now always show the general 5-hour and weekly limits; per-model
  limits are listed under them as sub-rows, whatever order the provider reports them in.
- Antigravity: each model row lists both its 5-hour and weekly limit, not only the tighter one.
- Codex was not found when it came with the ChatGPT or Codex desktop app, or from the official
  standalone installer, outside PATH. The known install locations on Linux and Windows are
  now searched.
- Codex Free's 30-day limit was labelled "Weekly"; it is now "Monthly".

## [0.3.2] - 2026-11-06

### Added
- Arch package: *Update* now installs the new release itself, with `pacman -U` through `pkexec`
  (it asks for your password), instead of only opening the release page. The package now depends
  on `polkit` for this.

## [0.3.1] - 2026-11-03

### Fixed
- GNOME: the tray ring's number was dark on the dark top bar and almost unreadable when the system
  used the light theme. It is now always drawn for a dark panel there.
- Install command on Ubuntu: it recognises Ubuntu's own AppIndicator extension, so it no longer
  asks for `sudo` to install what is already there or tells you to log out for nothing.
- Install command on GNOME: an extension it has just installed is now really enabled, for the next
  login; before, enabling it failed without a word and the icon stayed away after logging back in.
- Install command: it now adds what it used to leave to you. curl if it is missing (and the README
  gives a `wget` line for that case), the graphics libraries and fonts the AppImage needs, which
  made it crash on a minimal Fedora or openSUSE, and a font on Arch. It refreshes apt's package
  list first, retries failed downloads, falls back to extensions.gnome.org for the GNOME tray
  extension where there is no package (openSUSE), and tells you if it finds none of the tools
  QuotaRing reads limits from.
- `.deb`: it now depends on `pkexec`, which its *Update* needs, so installing it from App Center or
  by hand gets it too.

### Added
- GNOME without the tray extension: the Limits page says so and gives the one command that sets it
  up, with a button to copy it. This reaches people who installed from App Center or by hand, who
  never ran the install command. It can be dismissed for good.

### Documentation
- On GNOME a single click on the icon opens the menu and a double-click opens the popup; installing
  the `.deb` does not start the app.
- README: install section rewritten, with the commands each system needs, what to install for each
  provider, and the openSUSE case (no package for the GNOME tray extension).

## [0.3.0] - 2026-10-31

### Added
- Choose what the tray ring shows: the circle in a card's top-right corner puts that provider in
  the tray (its pinned limit, else its tightest), the circle before an Antigravity model puts that
  model there. Clicking the chosen circle again goes back to the tightest limit of all. The choice
  is saved.

## [0.2.0] - 2026-10-31

First public release.

### Added
- Tray icon drawn as a ring around the tightest current limit with its number, turning amber and
  red as it runs out: a thick ring with a gap around large pixel-drawn digits at the small tray
  sizes. Windows 11 shows it next to the clock on first run instead of under the overflow arrow;
  hiding it again in Windows settings is respected.
- Popup by the tray icon, also when it opens by itself (first start, a click on a notification).
  It stays where it opened while its page changes size, grows with its page up to 660 px (or the
  screen's height), and taller pages scroll under a fixed header. KDE Plasma Wayland: a
  layer-shell surface anchored by the panel, above the icon where it was last clicked (the panel
  corner before the first click); XWayland fallback elsewhere (`--xwayland`).
- Claude Code: 5-hour and weekly limits (plus per-model weekly caps) via the `claude` CLI's
  experimental `get_usage` control request; local token counts from `~/.claude/projects`.
- OpenAI Codex: ChatGPT-plan limits via `codex app-server`; local token counts from rollout logs.
- Google Antigravity: while it runs, the limits of its *View Usage* groups from its local language
  server (Linux and Windows), with the IDE's account-status cache as the fallback. Each model has
  its own row; the selected (or tightest) model shows its group's 5-hour limit on the outer ring
  and the weekly one on the inner ring. Local token counts from its conversation databases
  (read-only).
- Provider cards in two columns, rearranged by dragging; the order is saved.
- Tokens page: period and provider chips, total with what it would cost at API list prices
  (cache included), input / output / cache split, daily columns labelled with their values, and
  every model with its provider, cost and token split. Model ids read as names ("Gemini 3.8
  Flash", "Opus 5.5").
- API prices update themselves: LiteLLM's public price list at most once a week, OpenRouter's
  model list for models it lacks, and a built-in table for the rest (*Update API prices* in
  Settings).
- Notifications: warning levels of your choice (suggested ones or any percentage through
  *+ Custom*), limit full, limit reset (off by default), per
  provider, with a test button; the tray menu turns them off or mutes them for an hour or until
  tomorrow. They say what is left and when it comes back, carry the limit's ring as their icon,
  and clicking one opens the popup.
- Settings as a page of the popup: theme, accent colour, language (English / Turkish), percent
  left or used, start at login, notifications, one line per provider with Track and Limits
  switches, and refresh intervals, timeout and command paths under *Advanced*.
- Updates: a newer GitHub release shows a banner in the popup and an item in the tray menu.
  *Update* downloads it, checks it against the release's SHA256SUMS.txt, installs it and starts
  the new version: through the Windows installer, by swapping the folder of the Windows zip or
  Linux tarball, by replacing the AppImage, or through apt under pkexec for the .deb. The Arch
  package and source checkouts get a link to the release page. The downloaded installer is
  removed once the new version runs. GitHub is asked at most twice a day; *Check for updates* in
  Settings turns it off.
- One-line installs: `curl -fsSL …/install.sh | sh` on Linux (the .deb through apt on
  Debian/Ubuntu, else the AppImage in ~/.local/bin with a menu entry and the `quotaring`
  command) and `irm …/install.ps1 | iex` on Windows; both check the release's SHA256SUMS.txt and
  start the app when done, restarting a running copy on an update. On Linux it also installs the
  system packages the app needs when they are missing: FUSE 2 for the AppImage and, on GNOME, the
  AppIndicator extension for the tray. On Arch / CachyOS / Manjaro it installs the pacman package
  (with `layer-shell-qt` on KDE) instead of the AppImage, replacing an earlier AppImage install.
- Packages with fixed file names, so the README's links always fetch the newest version: Linux
  tarball, `.deb` and AppImage (built on Ubuntu 22.04), Arch package `quotaring-any.pkg.tar.zst`
  (runs on the system's Python and PySide6), Windows per-user
  installer and zip. The Linux builds use the system's `libstdc++`: the build machine's older
  copy kept newer Mesa drivers (Arch, CachyOS) from loading, so the app could not start.

[Unreleased]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.3.6...HEAD
[0.3.6]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.3.5...v0.3.6
[0.3.5]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.3.4...v0.3.5
[0.3.4]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.3.3...v0.3.4
[0.3.3]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/berat-kaan-akcan/quotaring/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/berat-kaan-akcan/quotaring/releases/tag/v0.2.0
