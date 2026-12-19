import argparse
import difflib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

COLLAPSED_FILES = {"uv.lock", "requirements.txt"}
LANGUAGES = {
    ".py": "python",
    ".sh": "bash",
    ".md": "markdown",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".toml": "ini",
    ".sql": "sql",
    ".html": "xml",
    ".js": "javascript",
    ".css": "css",
}
TEMPLATE = Path(__file__).with_name("template.html")
KINDS = {
    "behavior": ("!", "Changement de comportement", "high"),
    "new": ("+", "Nouveau code", "high"),
    "signature": ("ƒ", "Changement de signature", "high"),
    "info": ("i", "Explication", "medium"),
    "implementation": ("↻", "Remplacement d'implémentation", "medium"),
    "value": ("≠", "Changement de valeur", "medium"),
    "parameter": ("⚙", "Paramétrage", "medium"),
    "extract": ("⤴", "Extraction de variable", "medium"),
    "substitution": ("⇄", "Substitution seule", "low"),
    "dead": ("∅", "Code mort retiré", "low"),
    "move": ("↕", "Déplacement", "low"),
    "reformat": ("¶", "Reformatage", "low"),
    "import": ("⇲", "Import", "low"),
}
LEVEL_ORDER = {"high": 0, "medium": 1, "low": 2}
TOKEN = re.compile(r"[fbr]?\"[^\"]*\"|[fbr]?'[^']*'|\w+|\S")
NAME = re.compile(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*")
QUOTED_NAME = re.compile(r"([\"'])[A-Za-z_]\w*\1")
LITERAL = re.compile(r"[fbr]?\"[^\"]*\"|[fbr]?'[^']*'|-?\d[\w.]*|True|False|None")
ASSIGNMENT = re.compile(r"^\s*([A-Za-z_]\w*)\s*(?::[^=]+)?=(?!=)\s*(.+?)\s*$")
DEF = re.compile(r"^\s*(async\s+)?def\s")
MIN_MOVED_LINE = 8
IMPORT_LINE = re.compile(r"^\s*(from\s+\S+\s+)?import\s|^\s+[A-Za-z_]\w*,?\s*$|^\s*\)\s*$")
MIN_PAIR_SIMILARITY = 0.6
TEMPLATED = re.compile(r"f[\"'].*\{.+\}.*[\"']")
SWAP_TEXTS = {
    "substitution": "Seuls des noms changent.",
    "parameter": "Une valeur fixe devient un nom, ou l'inverse.",
    "value": "Seule une valeur littérale change.",
    "extract": "L'expression est remplacée par une variable calculée plus haut.",
}

Swap = tuple[str, str]
Note = tuple[str, str, list[Swap]]
Notes = dict[int, list[Note]]
Pairs = dict[int, int]
Spans = list[tuple[int, int, str]]
MAX_LOCALIZED_CHANGE = 0.6
SIGNATURE_TEXT = "Les paramètres, leurs types ou le type de retour changent."
GENERIC_REASONS = {
    "import": "Le code ajouté dans ce commit utilise ce nom.",
    "reformat": "Mise en forme de black. Le code ne change pas.",
}
Mark = tuple[int, int, int]
STRUCTURE = {
    ".py": re.compile(r"^\s*(async\s+def|def|class|for|while|if|elif|else|try|except|finally|match|case)\b"),
    ".sh": re.compile(r"^\s*(if|elif|else|for|while|until|case)\b|^\s*[A-Za-z_]\w*\s*\(\)\s*\{"),
}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def split_files(patch: str) -> list[tuple[str, list[str]]]:
    files: list[tuple[str, list[str]]] = []
    for line in patch.splitlines():
        header = re.match(r"diff --git a/(.+) b/(.+)", line)
        if header:
            files.append((header.group(2), []))
        elif files and not line.startswith(("index ", "--- ", "+++ ", "new file mode", "deleted file mode")):
            files[-1][1].append(line)
    return files


def add_note(notes: Notes, index: int, kind: str, text: str, swaps: list[Swap] | None = None) -> None:
    line_notes = notes.setdefault(index, [])
    previous = next((note for note in line_notes if note[0] == kind), None)
    line_notes[:] = [note for note in line_notes if note[0] != kind]
    line_notes.append((kind, text, swaps or (previous[2] if previous else [])))


def classify_swap(before: str, after: str, extracted: dict[str, str]) -> str | None:
    if NAME.fullmatch(after) and extracted.get(after) == before.replace(" ", ""):
        return "extract"
    if NAME.fullmatch(before) and NAME.fullmatch(after):
        return "substitution"
    if QUOTED_NAME.fullmatch(before) and QUOTED_NAME.fullmatch(after) and before[0] == after[0]:
        return "substitution"
    if LITERAL.fullmatch(before) and TEMPLATED.fullmatch(after) and not TEMPLATED.fullmatch(before):
        return "parameter"
    if LITERAL.fullmatch(before) and LITERAL.fullmatch(after):
        return "value"
    if (LITERAL.fullmatch(before) and NAME.fullmatch(after)) or (NAME.fullmatch(before) and LITERAL.fullmatch(after)):
        return "parameter"
    return None


def classify_pair(old: str, new: str, extracted: dict[str, str]) -> dict[str, list[Swap]] | None:
    old_tokens, new_tokens = TOKEN.findall(old), TOKEN.findall(new)
    swaps: dict[str, list[Swap]] = {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old_tokens, new_tokens, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        before, after = "".join(old_tokens[i1:i2]), "".join(new_tokens[j1:j2])
        kind = classify_swap(before, after, extracted) if tag == "replace" else None
        if kind is None:
            return None
        if (before, after) not in swaps.setdefault(kind, []):
            swaps[kind].append((before, after))
    return swaps


def similarity(old: str, new: str) -> float:
    return difflib.SequenceMatcher(None, TOKEN.findall(old), TOKEN.findall(new), autojunk=False).ratio()


def def_name(code: str) -> str | None:
    match = re.match(r"^\s*(?:async\s+)?def\s+(\w+)", code)
    return match.group(1) if match else None


def note_pair(notes: Notes, index: int, old: str, new: str, extracted: dict[str, str]) -> bool:
    old_code, new_code = old[1:], new[1:]
    if TOKEN.findall(old_code) == TOKEN.findall(new_code):
        add_note(notes, index, "reformat", "Seuls les espaces changent.")
        return True
    swaps = classify_pair(old_code, new_code, extracted)
    dropped = ASSIGNMENT.match(old_code)
    if swaps is None and dropped and not ASSIGNMENT.match(new_code):
        swaps = classify_pair(dropped.group(2), new_code.strip(), extracted)
        if swaps is not None:
            add_note(notes, index, "dead", f"L'affectation à {dropped.group(1)} est retirée : la variable n'était pas lue.")
    if swaps is None:
        return False
    for kind, items in swaps.items():
        add_note(notes, index, kind, SWAP_TEXTS[kind], items)
    if DEF.match(old_code) and DEF.match(new_code):
        add_note(notes, index, "signature", SIGNATURE_TEXT, [(old_code.strip(), new_code.strip())])
    return True


def blocks(lines: list[str]) -> list[tuple[list[int], list[int]]]:
    found = []
    i = 0
    while i < len(lines):
        removed = []
        while i < len(lines) and lines[i].startswith("-"):
            removed.append(i)
            i += 1
        added = []
        while i < len(lines) and lines[i].startswith("+"):
            added.append(i)
            i += 1
        if removed or added:
            found.append((removed, added))
        else:
            i += 1
    return found


def extracted_variables(lines: list[str]) -> dict[str, str]:
    extracted = {}
    for line in lines:
        match = ASSIGNMENT.match(line[1:]) if line.startswith("+") else None
        if match:
            extracted[match.group(1)] = match.group(2).replace(" ", "")
    return extracted


def note_moves(lines: list[str], notes: Notes, paired: Pairs, spans: Spans) -> None:
    def key(i: int) -> str:
        return lines[i][1:].strip()

    def movable(i: int) -> bool:
        return i not in paired and len(key(i)) >= MIN_MOVED_LINE and any(c.isalnum() for c in key(i))

    removed = {key(i) for i, line in enumerate(lines) if line.startswith("-") and movable(i)}
    added = {key(i) for i, line in enumerate(lines) if line.startswith("+") and movable(i)}
    for sign, others, text in (("+", removed, "Bloc déplacé ici, sans changement"), ("-", added, "Bloc déplacé ailleurs")):
        run: list[int] = []
        for i in range(len(lines) + 1):
            if i < len(lines) and lines[i].startswith(sign) and movable(i) and key(i) in others:
                run.append(i)
            elif run:
                add_note(notes, run[0], "move", f"{text} ({len(run)} ligne(s)).")
                if len(run) > 1:
                    spans.append((run[0], run[-1], "move"))
                run = []


def pair(paired: Pairs, old: int, new: int) -> None:
    paired[old], paired[new] = new, old


def note_block(
    lines: list[str], removed: list[int], added: list[int], notes: Notes, paired: Pairs, spans: Spans
) -> None:
    extracted = extracted_variables(lines)
    if TOKEN.findall("".join(lines[i][1:] for i in removed)) == TOKEN.findall("".join(lines[i][1:] for i in added)):
        add_note(notes, added[0], "reformat", f"Reformatage seul sur {len(added)} ligne(s) : mêmes tokens.")
        paired.update({i: -1 for i in removed + added})
        spans.append((removed[0] if removed else added[0], added[-1], "reformat"))
        return
    unused = list(removed)
    leftover = []
    for index in added:
        new_code = lines[index][1:]
        ranked = sorted(unused, key=lambda k: similarity(lines[k][1:], new_code), reverse=True)
        close = [k for k in ranked if similarity(lines[k][1:], new_code) >= MIN_PAIR_SIMILARITY]
        match = next((k for k in close if note_pair(notes, index, lines[k], lines[index], extracted)), None)
        if match is None and close:
            match = close[0]
            if DEF.match(new_code) and DEF.match(lines[match][1:]):
                add_note(notes, index, "signature", SIGNATURE_TEXT, [(lines[match][1:].strip(), new_code.strip())])
        if match is not None:
            unused.remove(match)
            pair(paired, match, index)
            continue
        leftover.append(index)
        old_def = next(
            (k for k in ranked if DEF.match(lines[k][1:]) and (def_name(lines[k][1:]) == def_name(new_code) or k in close)),
            None,
        )
        if DEF.match(new_code) and old_def is not None:
            add_note(notes, index, "signature", SIGNATURE_TEXT, [(lines[old_def][1:].strip(), new_code.strip())])
            unused.remove(old_def)
            pair(paired, old_def, index)
            leftover.remove(index)
    if not unused:
        note_runs(notes, spans, lines, leftover, "new", "{} ligne(s) ajoutée(s) dans une zone modifiée.")


def note_runs(notes: Notes, spans: Spans, lines: list[str], indexes: list[int], kind: str, text: str) -> None:
    run: list[int] = []
    for index in indexes + [-2]:
        if run and index != run[-1] + 1:
            content = [i for i in run if any(c.isalnum() for c in lines[i])]
            if content and all(IMPORT_LINE.match(lines[i][1:]) for i in content):
                add_note(notes, content[0], "import", f"{len(run)} ligne(s) d'import ajoutée(s).")
                if content[-1] > content[0]:
                    spans.append((content[0], content[-1], "import"))
            elif content:
                add_note(notes, content[0], kind, text.format(len(run)))
            run = []
        run.append(index)


def detect_notes(lines: list[str]) -> tuple[Notes, Pairs, Spans]:
    notes: Notes = {}
    paired: Pairs = {}
    spans: Spans = []
    if lines and lines[0].startswith("@@ -0,0"):
        add_note(notes, 1, "new", f"Nouveau fichier : {sum(1 for line in lines if line.startswith('+'))} lignes.")
        return notes, paired, spans
    for removed, added in blocks(lines):
        if added and not removed:
            note_runs(notes, spans, lines, added, "new", "{} ligne(s) ajoutée(s) sans équivalent supprimé.")
        elif added:
            note_block(lines, removed, added, notes, paired, spans)
    note_moves(lines, notes, paired, spans)
    return notes, paired, spans


def swap_key(before: str, after: str) -> Swap:
    return before.replace(" ", ""), after.replace(" ", "")


def change_ranges(old: str, new: str) -> tuple[list[tuple[int, int, Swap]], list[tuple[int, int, Swap]]] | None:
    old_spans = [(m.group(), m.start(), m.end()) for m in TOKEN.finditer(old)]
    new_spans = [(m.group(), m.start(), m.end()) for m in TOKEN.finditer(new)]
    matcher = difflib.SequenceMatcher(None, [t[0] for t in old_spans], [t[0] for t in new_spans], autojunk=False)
    old_ranges, new_ranges = [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        swap = swap_key("".join(t[0] for t in old_spans[i1:i2]), "".join(t[0] for t in new_spans[j1:j2]))
        if i2 > i1:
            old_ranges.append((old_spans[i1][1], old_spans[i2 - 1][2], swap))
        if j2 > j1:
            new_ranges.append((new_spans[j1][1], new_spans[j2 - 1][2], swap))
    changed = sum(end - start for start, end, _ in old_ranges + new_ranges)
    if not old_ranges + new_ranges or changed > MAX_LOCALIZED_CHANGE * (len(old.strip()) + len(new.strip())):
        return None
    return old_ranges, new_ranges


def occurrences(text: str, needle: str, taken: list[tuple[int, int]]) -> list[tuple[int, int]]:
    head = r"(?<!\w)" if needle[:1].isalnum() or needle[:1] == "_" else ""
    tail = r"(?!\w)" if needle[-1:].isalnum() or needle[-1:] == "_" else ""
    found = []
    for match in re.finditer(head + re.escape(needle) + tail, text):
        span = (match.start(), match.end())
        if not any(span[0] < end and start < span[1] for start, end in taken + found):
            found.append(span)
    return found


def group_marks(old: str, new: str, swaps: list[tuple[str, str, int]]) -> tuple[list[Mark], list[Mark]]:
    old_marks: list[Mark] = []
    new_marks: list[Mark] = []
    for before, after, color in sorted(swaps, key=lambda swap: -len(swap[0]) - len(swap[1])):
        old_taken = [(start, end) for start, end, _ in old_marks]
        new_taken = [(start, end) for start, end, _ in new_marks]
        in_old = occurrences(old, before, old_taken) if before else []
        in_new = occurrences(new, after, new_taken) if after else []
        still_in_new = bool(before) and bool(occurrences(new, before, []))
        already_in_old = bool(after) and bool(occurrences(old, after, []))
        if before and after:
            applies = bool(in_old and in_new) and not (still_in_new and already_in_old)
        else:
            applies = bool(in_old) and not still_in_new if before else bool(in_new) and not already_in_old
        if applies:
            old_marks += [(start, end, color) for start, end in in_old]
            new_marks += [(start, end, color) for start, end in in_new]
    return old_marks, new_marks


def neutral_marks(line_ranges: list[tuple[int, int, Swap]], marks: list[Mark]) -> list[Mark]:
    return [
        (start, end, -1)
        for start, end, _ in line_ranges
        if not any(start < mark_end and mark_start < end for mark_start, mark_end, _ in marks)
    ]


def inline_marks(
    lines: list[str], paired: Pairs, groups: list[dict], unknown: set[Swap]
) -> dict[int, list[Mark]]:
    swaps = [(before, after, color) for color, group in enumerate(groups) for before, after in group["swaps"]]
    marks = {}
    for old, new in paired.items():
        if new < 0 or not lines[old].startswith("-"):
            continue
        old_code, new_code = lines[old][1:], lines[new][1:]
        old_marks, new_marks = group_marks(old_code, new_code, swaps)
        ranges = change_ranges(old_code, new_code)
        if ranges:
            old_marks += neutral_marks(ranges[0], old_marks)
            new_marks += neutral_marks(ranges[1], new_marks)
            unknown.update(
                swap
                for start, end, swap in ranges[0] + ranges[1]
                if (start, end, -1) in old_marks + new_marks
            )
        if old_marks or new_marks:
            marks[old], marks[new] = sorted(old_marks), sorted(new_marks)
    return marks


def build_palette(groups: list[dict]) -> dict[Swap, int]:
    return {swap_key(*swap): color for color, group in enumerate(groups) for swap in group["swaps"]}


def render_groups(groups: list[dict]) -> str:
    chips = "".join(
        f'<span class="grp"><span class="sw c{color % 6}"></span>{html.escape(group["label"])}</span>'
        for color, group in enumerate(groups)
    )
    return f'<div class="groups"><span class="groups-title">Groupes de changements</span>{chips}</div>' if chips else ""


def note_text(entry: dict) -> str:
    for field, label in (("cause", "Objectif"), ("consequence", "Origine")):
        if entry.get(field):
            return f"{label}\t{entry[field]}\n{entry['text']}"
    return entry["text"]


def reason_matches(reason: dict, path: str, line: str, note: Note) -> bool:
    if reason["kind"] != note[0]:
        return False
    if "file" in reason and path != reason["file"] and not path.endswith("/" + reason["file"]):
        return False
    if "match" in reason and reason["match"] not in line:
        return False
    return "swap" not in reason or tuple(reason["swap"]) in note[2]


def apply_reasons(
    sha: str, path: str, lines: list[str], reasons: list[dict], notes: Notes, manual: set[tuple[int, str]]
) -> None:
    for index, line_notes in notes.items():
        for position, note in enumerate(line_notes):
            if (index, note[0]) in manual:
                continue
            reason = next((r for r in reasons if reason_matches(r, path, lines[index], note)), None)
            text = note_text(reason) if reason else GENERIC_REASONS.get(note[0])
            if text:
                line_notes[position] = (note[0], text, note[2])
            else:
                print(f"{sha} {path}: no reason for {note[0]} on {lines[index][:60]!r}", file=sys.stderr)


def manual_notes(
    sha: str, path: str, lines: list[str], annotations: list[dict], notes: Notes, spans: Spans
) -> set[tuple[int, str]]:
    manual = set()
    for annotation in annotations:
        if path != annotation["file"] and not path.endswith("/" + annotation["file"]):
            continue
        candidates = [i for i, line in enumerate(lines) if annotation["match"] in line]
        changed = [i for i in candidates if lines[i][:1] in "+-"]
        if not candidates:
            print(f"{sha} {path}: no line matches {annotation['match']!r}", file=sys.stderr)
            continue
        swaps = [(before, after) for before, after in annotation.get("swaps", [])]
        kind = annotation.get("kind", "info")
        for index in changed if annotation.get("all") and changed else [(changed or candidates)[0]]:
            add_note(notes, index, kind, note_text(annotation), swaps)
            manual.add((index, kind))
            if annotation.get("block"):
                end = index
                while end + 1 < len(lines) and (
                    lines[end + 1][:1] == "-" or (lines[end + 1][:1] == "+" and lines[end + 1][1:].strip())
                ):
                    end += 1
                if end > index:
                    spans.append((index, end, kind))
            elif "to" in annotation:
                end = next((i for i in range(index, len(lines)) if annotation["to"] in lines[i]), None)
                if end is None:
                    print(f"{sha} {path}: no line after {annotation['match']!r} matches {annotation['to']!r}", file=sys.stderr)
                elif end > index:
                    spans.append((index, end, kind))
    return manual


def uncovered_lines(lines: list[str], notes: Notes, paired: Pairs, spans: Spans) -> list[tuple[int, int]]:
    in_span = {i for start, end, _ in spans for i in range(start, end + 1)}

    def covered(i: int) -> bool:
        return i in notes or i in in_span or (i in paired and (paired[i] == -1 or paired[i] in notes))

    runs: list[tuple[int, int]] = []
    start, count = None, 0
    for index, line in enumerate(lines + [" "]):
        blank = line[:1] in "+-" and not line[1:].strip()
        if line[:1] in "+-" and not blank and not covered(index):
            start, count = (index if start is None else start), count + 1
        elif not blank and start is not None:
            runs.append((start, count))
            start, count = None, 0
    return runs


def unexplained_structures(path: str, lines: list[str], notes: Notes) -> list[int]:
    pattern = STRUCTURE.get(Path(path).suffix)
    if pattern is None:
        return []
    return [i for i, line in enumerate(lines) if line.startswith("+") and pattern.match(line[1:]) and i not in notes]


def render_marker(kind: str, text: str, swaps: list[Swap], palette: dict[Swap, int], labels: list[str]) -> str:
    glyph, label, level = KINDS[kind]
    rows = []
    for before, after in swaps:
        color = palette.get(swap_key(before, after), -1)
        rows.append([before, after, color, labels[color] if color >= 0 else ""])
    swaps_attr = f' data-swaps="{html.escape(json.dumps(rows, ensure_ascii=False))}"' if rows else ""
    return (
        f'<button type="button" class="note k-{kind} lvl-{level}" aria-label="{label}" '
        f'data-label="{label}" data-note="{html.escape(text)}"{swaps_attr}>{glyph}</button>'
    )


def span_lanes(spans: Spans) -> list[int]:
    lanes: list[int] = []
    ends: list[int] = []
    for start, end, _ in spans:
        lane = next((k for k, last in enumerate(ends) if last < start), len(ends))
        if lane < len(ends):
            ends[lane] = end
        else:
            ends.append(end)
        lanes.append(lane)
    return lanes


def render_bars(
    index: int, spans: Spans, lanes: list[int], notes: Notes, span_id: str, palette: dict[Swap, int], labels: list[str]
) -> str:
    if not spans:
        return ""
    cells = ['<span class="bar-gap"></span>'] * (max(lanes) + 1)
    for number, ((start, end, kind), lane) in enumerate(zip(spans, lanes)):
        if not start <= index <= end:
            continue
        note = next((n for n in notes.get(start, []) if n[0] == kind), (kind, "", []))
        position = "single" if start == end else "start" if index == start else "end" if index == end else "mid"
        marker = render_marker(*note, palette, labels)
        cells[lane] = marker.replace(
            'class="note ', f'tabindex="-1" aria-hidden="true" data-span="{span_id}-{number}" class="note bar {position} ', 1
        )
    return f'<span class="br">{"".join(cells)}</span>'


def render_line(
    line: str,
    line_notes: list[Note],
    marks: list[Mark],
    palette: dict[Swap, int],
    labels: list[str],
    anchor: str | None = None,
    bars: str = "",
    span_starts: dict[str, str] | None = None,
) -> str:
    if line.startswith("@@"):
        return f'<span class="ln hunk">{html.escape(line)}</span>'
    kind, sign, code = {"+": ("add", "+", line[1:]), "-": ("del", "-", line[1:])}.get(
        line[:1], ("ctx", " ", line[1:] if line.startswith(" ") else line)
    )
    ordered = sorted(line_notes, key=lambda note: LEVEL_ORDER[KINDS[note[0]][2]])
    levels = {KINDS[note[0]][2] for note in ordered}
    emphasis = " imp-high" if "high" in levels else " imp-medium" if "medium" in levels else ""
    markers = "".join(
        render_marker(*note, palette, labels).replace(
            'class="note ', f'data-span="{(span_starts or {})[note[0]]}" class="note ', 1
        )
        if note[0] in (span_starts or {})
        else render_marker(*note, palette, labels)
        for note in ordered
    )
    marks_attr = f' data-marks="{json.dumps(marks)}"' if marks else ""
    anchor_attr, back = "", ""
    if anchor:
        anchor_attr = f' id="{anchor}"'
        back = '<button type="button" class="to-flow" title="Remonter à ce changement dans le schéma">↑ schéma</button>'
    return (
        f'<span class="ln {kind}{emphasis}"{anchor_attr}>{bars}<span class="sg">{sign}</span><span class="nt">{markers}</span>'
        f'<span class="c"{marks_attr}>{html.escape(code)}</span>{back}</span>'
    )


def render_file(
    path: str,
    lines: list[str],
    notes: Notes,
    spans: Spans,
    marks: dict[int, list[Mark]],
    palette: dict[Swap, int],
    labels: list[str],
    anchors: dict[int, str],
    span_id: str,
) -> str:
    added = sum(1 for line in lines if line.startswith("+"))
    removed = sum(1 for line in lines if line.startswith("-"))
    language = LANGUAGES.get(Path(path).suffix, "plaintext")
    is_open = "" if Path(path).name in COLLAPSED_FILES else " open"
    gutter = max((len(line_notes) for line_notes in notes.values()), default=1)
    spans = sorted(spans)
    lanes = span_lanes(spans)
    starts: dict[int, dict[str, str]] = {}
    for number, (start, _, kind) in enumerate(spans):
        starts.setdefault(start, {})[kind] = f"{span_id}-{number}"
    body = "".join(
        render_line(
            line,
            notes.get(i, []),
            marks.get(i, []),
            palette,
            labels,
            anchors.get(i),
            render_bars(i, spans, lanes, notes, span_id, palette, labels),
            starts.get(i),
        )
        for i, line in enumerate(lines)
    )
    return (
        f'<details class="file"{is_open}><summary><span class="path">{html.escape(path)}</span>'
        f'<span class="stat"><span class="plus">+{added}</span> <span class="minus">−{removed}</span></span></summary>'
        f'<div class="code"><pre data-lang="{language}" style="--markers: {gutter}">{body}</pre></div></details>'
    )


def find_line(path: str, lines: list[str], target: dict) -> int | None:
    if path != target["file"] and not path.endswith("/" + target["file"]):
        return None
    candidates = [i for i, line in enumerate(lines) if target["match"] in line]
    changed = [i for i in candidates if lines[i][:1] in "+-"]
    return (changed or candidates or [None])[0]


def resolve_flow(sha: str, flow: list[dict], files: list[tuple[str, list[str]]]) -> dict[tuple[int, int], str]:
    anchors: dict[tuple[int, int], str] = {}
    for step in flow:
        for change in step.get("changes", []):
            found = next(
                (
                    (file_index, line_index)
                    for file_index, (path, lines) in enumerate(files)
                    if (line_index := find_line(path, lines, change)) is not None
                ),
                None,
            )
            if found is None:
                print(f"{sha}: flow change {change['label']!r} matches no line ({change['match']!r})", file=sys.stderr)
                continue
            change["anchor"] = anchors.setdefault(found, f"l-{sha}-{found[0]}-{found[1]}")
    return anchors


def render_flow_changes(changes: list[dict]) -> str:
    return "".join(
        f'<button type="button" class="flow-change k-{change.get("kind", "info")}" data-target="{change["anchor"]}">'
        f"{html.escape(change['label'])}</button>"
        for change in changes
        if "anchor" in change
    )


def render_flow_item(item: dict) -> str:
    detail = f'<span class="sm-detail">{item["detail"]}</span>' if item.get("detail") else ""
    if "phase" in item:
        return f'<li class="sm-phase"><span>{item["phase"]}</span></li>'
    if "state" in item:
        return f'<li class="sm-state"><div class="sm-box"><span class="sm-name">{item["state"]}</span>{detail}</div></li>'
    changes = render_flow_changes(item.get("changes", []))
    state = " is-changed" if changes else ""
    chips = f'<div class="sm-changes">{changes}</div>' if changes else ""
    return (
        f'<li class="sm-trans{state}"><span class="sm-arrow" aria-hidden="true"></span>'
        f'<div class="sm-label"><span class="sm-name">{item["transition"]}</span>{detail}{chips}</div></li>'
    )


def render_flow(sha: str, flow: list[dict]) -> str:
    if not flow:
        return ""
    return (
        f'<figure class="flow" id="flow-{sha}"><figcaption>Flot d\'exécution : états et transitions</figcaption>'
        f'<div class="sm-legend"><span class="sm-key-state">donnée / état</span>'
        f'<span class="sm-key-trans">code qui transforme</span><span class="sm-key-changed">touché par le commit</span></div>'
        f'<ol class="sm">{"".join(render_flow_item(item) for item in flow)}</ol></figure>'
    )


def render_commit(index: int, total: int, sha: str, why: str, commit_notes: dict[str, list[dict]]) -> str:
    subject = git("show", "-s", "--format=%s", sha).strip()
    groups = commit_notes["groups"]
    palette, labels = build_palette(groups), [group["label"] for group in groups]
    files = split_files(git("show", "--format=", "--patch", "--no-color", "-M", sha))
    flow = commit_notes["flows"]
    anchors = resolve_flow(sha, flow, files)
    unknown: set[Swap] = set()
    rendered = []
    for file_index, (path, lines) in enumerate(files):
        notes, paired, spans = detect_notes(lines)
        manual = manual_notes(sha, path, lines, commit_notes["annotations"], notes, spans)
        apply_reasons(sha, path, lines, commit_notes["reasons"], notes, manual)
        if Path(path).name not in COLLAPSED_FILES:
            for line_index, count in uncovered_lines(lines, notes, paired, spans):
                print(f"{sha} {path}: {count} line(s) without marker from {lines[line_index][:70]!r}", file=sys.stderr)
            for line_index in unexplained_structures(path, lines, notes):
                print(f"{sha} {path}: no marker on new function/loop/condition {lines[line_index][:70]!r}", file=sys.stderr)
        marks = inline_marks(lines, paired, groups, unknown)
        file_anchors = {line_index: anchor for (f, line_index), anchor in anchors.items() if f == file_index}
        rendered.append(
            render_file(path, lines, notes, spans, marks, palette, labels, file_anchors, f"{sha}-{file_index}")
        )
    for before, after in sorted(unknown):
        print(f"{sha}: neutral frame (no group) for {before!r} -> {after!r}", file=sys.stderr)
    to_flow = (
        '<button type="button" class="head-flow" title="Remonter au schéma du commit">↑ schéma</button>' if flow else ""
    )
    return (
        f'<details class="commit" data-sha="{sha}" open><summary class="commit-head">'
        f'<span class="idx">{index}/{total}</span><code class="sha">{sha}</code>'
        f'<span class="subject">{html.escape(subject)}</span>{to_flow}'
        f'<label class="seen"><input type="checkbox" id="seen-{sha}"> Vu</label></summary>'
        f'<div class="commit-body"><div class="why">{why}</div>{render_flow(sha, flow)}{render_groups(groups)}'
        f'{"".join(rendered)}</div></details>'
    )


def render_legend() -> str:
    groups = {"high": "À relire en priorité", "medium": "À vérifier", "low": "Secondaire"}
    parts = []
    for level, title in groups.items():
        items = "".join(
            f'<span class="legend-item"><span class="note k-{kind} lvl-{level}">{glyph}</span>{label}</span>'
            for kind, (glyph, label, kind_level) in KINDS.items()
            if kind_level == level
        )
        parts.append(f'<div class="legend-group"><span class="legend-title">{title}</span>{items}</div>')
    parts.append(
        '<div class="legend-group"><span class="legend-title">Plusieurs lignes</span><span class="legend-item">'
        '<span class="note bar single k-info lvl-medium"></span>Barre : une bulle pour une suite de lignes'
        "</span></div>"
    )
    return "".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--notes", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    notes = json.loads(args.notes.read_text(encoding="utf-8"))
    shas = git("log", "--reverse", "--format=%h", f"{args.base}..HEAD").split()
    commits = "".join(
        render_commit(
            i,
            len(shas),
            sha,
            notes["commits"].get(sha, ""),
            {key: notes.get(key, {}).get(sha, []) for key in ("annotations", "reasons", "groups", "flows")},
        )
        for i, sha in enumerate(shas, 1)
    )
    page = TEMPLATE.read_text(encoding="utf-8")
    for key in ("title", "eyebrow", "heading", "intro"):
        page = page.replace(f"{{{{{key}}}}}", notes[key])
    page = page.replace("{{legend}}", render_legend())
    args.output.write_text(page.replace("{{commits}}", commits), encoding="utf-8")


if __name__ == "__main__":
    main()
