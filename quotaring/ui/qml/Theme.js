.pragma library
// Shared helpers for the popup.

function pct(view, n) {
    return view && view.language === "tr" ? "%" + n : n + "%";
}

// Level of a limit from what is left: the colour language of the widget.
function levelOf(remaining, limited) {
    if (limited || remaining <= 10) return "bad";
    if (remaining <= 30) return "warn";
    return "ok";
}

// Whether a saved pin or tray choice means this row; see viewmodel.row_matches.
function rowMatches(row, target) {
    if (!row || !target) return false;
    if (target.startsWith("group:")) {
        const parts = target.slice(6).split("|");
        return row.group ? row.group === parts[0] : parts.indexOf(row.label, 1) >= 0;
    }
    return row.key === target || row.label === target
        || (row.aliases || []).indexOf(target) >= 0
        || (row.members || []).indexOf(target) >= 0;
}
