#!/usr/bin/env python3
"""Build the scheduled-task setup pack from a Claude data export.

The export lists every scheduled task with its exact prompt and schedule, but not the project it belongs to.
This script joins the export with what was read from the source account's pages and writes one Markdown file
that the owner attaches to a chat in each destination project.

Usage:
    python3 build_task_pack.py ROUTINES_JSON --out PACK.md
                               [--tasks-page TASKS_PAGE_JSON] [--mapping-dir DIR]
                               [--projects NEW_PROJECTS_JSON]
                               [--last "Task name,Task name"]
                               [--keywords KEYWORDS_JSON] [--export-date "2026-01-31 16:00"]

    ROUTINES_JSON     routines.json from the export (cloud task data)
    --tasks-page      JSON saved during the mapping pass:
                      {"tasks": [{"id": "...", "name": "...", "schedule": "...", "project": "..."}]}
                      Gives each task's project and a readable schedule.
    --mapping-dir     folder of project-page JSON files. A task that a project page lists under
                      "scheduled_tasks" gets that project when the tasks page does not name one. Also used to
                      learn each old project ID.
    --projects        new_projects.json: {"<project>": {"url": ".../project/<new id>", "old_uuid": "<old id>"}}
    --last            task names to put at the end (jobs that send, file or move things). Comma-separated; may
                      be repeated, with a name that contains a comma in an option of its own
    --keywords        JSON {"Label": ["regex", ...]} replacing the built-in hint list

The script does not write over an existing pack: build to a new name.

Values shaped like secrets are replaced in the pack and the task is listed under "Needs attention". The shapes
are a fixed list (the same one the chat restore uses, plus long random strings), so read every prompt before
handing the pack over. A long random string that was really the ID of a document or folder is replaced too;
the note says to copy it from the live task.
"""
import argparse
import importlib.util
import os
import re
import sys

UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
SECRET_PATTERNS = [
    ("API key", re.compile(r"sk-[A-Za-z0-9]{2,6}-[A-Za-z0-9_\-]{16,}")),
    ("bearer token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._\-]{16,}")),
    ("named secret", re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_ \-]?key)\b\s*[:=]\s*[\"']?[^\s\"'\[\]<>]{6,}")),
    ("long random string", re.compile(r"(?<![A-Za-z0-9/_\-.])[A-Za-z0-9_\-]{32,}(?![A-Za-z0-9/_\-.])")),
]
REMOVED = "[POSSIBLE SECRET REMOVED]"

DEFAULT_KEYWORDS = {
    "Microsoft 365": [r"\boutlook\b", r"microsoft 365", r"\bsharepoint\b", r"\bonedrive\b", r"\bteams\b"],
    "Google Workspace": [r"\bgmail\b", r"google drive", r"google calendar", r"google docs", r"google sheets"],
    "Slack": [r"\bslack\b"],
    "Box": [r"\bBox\b"],
    "Notion": [r"\bnotion\b"],
    "GitHub": [r"\bgithub\b"],
    "meeting transcripts": [r"\btranscripts?\b"],
    "web": [r"web search", r"web fetch", r"\bfetch(es|ed)?\b the"],
    "memory": [r"\bmemory\b"],
    "linked folder": [r"[A-Za-z]:\\", r"\blinked folder\b", r"\brequest access to\b"],
}
CASE_SENSITIVE_LABELS = {"Box"}

DOW = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
NO_PROJECT = "(no project)"
UNKNOWN = "(project not known)"


def load(name):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py')
    if not os.path.exists(p):
        sys.exit("%s.py must sit next to this script (looked for %s). Copy the whole scripts folder." % (name, p))
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def clock(hour, minute):
    h = int(hour)
    m = int(minute)
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return "%d:%02d %s" % (h12, m, suffix)


def describe_schedule(X, schedule):
    """Return (readable, raw). Falls back to the raw text when the pattern is unusual."""
    raw = X.schedule_text(schedule)
    if not raw:
        return "Manual (no schedule)", "manual"
    if isinstance(schedule, dict) and schedule.get("run_once_at") and not schedule.get("cron"):
        return "Once, at %s" % raw, raw
    zone, body = "UTC", raw
    m = re.match(r"^(?:CRON_)?TZ=(\S+)\s+(.*)$", raw)
    if m:
        zone, body = m.group(1), m.group(2)
    parts = body.split()
    if len(parts) != 5:
        return raw, raw
    minute, hour, dom, mon, dow = parts
    if not (minute.isdigit() and hour.isdigit() and int(hour) < 24 and int(minute) < 60):
        return raw, raw
    at = clock(hour, minute)
    text = None
    if dom == "*" and mon == "*" and dow == "*":
        text = "Daily at %s" % at
    elif dom == "*" and mon == "*" and dow in ("1-5",):
        text = "Weekdays at %s" % at
    elif dom == "*" and mon == "*" and dow.isdigit() and int(dow) <= 7:
        text = "Every %s at %s" % (DOW[int(dow)], at)
    elif dom.isdigit() and mon == "*" and dow == "*":
        text = "Monthly on day %d at %s" % (int(dom), at)
    if not text:
        return raw, raw
    return "%s (%s)" % (text, zone), raw


def page_files(X, mapping_dir):
    """Every project-page object under mapping_dir (searched through sub-folders too)."""
    out = []
    if mapping_dir and os.path.isdir(mapping_dir):
        for dp, dn, fn in os.walk(mapping_dir):
            dn.sort()
            for f in sorted(fn):
                if f.lower().endswith('.json'):
                    d, why = X.try_json(os.path.join(dp, f))
                    if why:
                        print("WARNING: page file not read (%s): %s" % (why, os.path.join(dp, f)))
                    elif isinstance(d, dict) and isinstance(d.get("project"), str) and d["project"].strip():
                        out.append(d)
    return out


def old_project_ids(projects, pages):
    """Map old project id -> project name, from new_projects.json and the page files."""
    ids = {}
    for name, info in (projects or {}).items():
        if info.get("old_uuid"):
            ids[str(info["old_uuid"]).lower()] = name
    for d in pages:
        if d.get("old_project_uuid"):
            ids[str(d["old_project_uuid"]).lower()] = str(d["project"])
    return ids


def scrub_secrets(br, prompt):
    """Replace anything shaped like a secret. Returns (clean prompt, list of kinds found)."""
    kinds = []
    clean, n = br.scrub(prompt)                      # the shapes the chat restore replaces
    if n:
        kinds.append("known key or password shape")
    for kind, rx in SECRET_PATTERNS:
        def repl(m, kind=kind):
            text = m.group(0)
            if '[REDACTED' in text:
                return text
            if kind == "long random string":
                if UUID_RE.fullmatch(text):
                    return text
                if not (re.search(r"[0-9]", text) and re.search(r"[A-Za-z]", text)):
                    return text
                chunks = [c for c in re.split(r"[-_]", text) if c]
                if len(chunks) >= 3 and all(c.isalpha() or c.isdigit() for c in chunks):
                    return text  # a slug such as some-file-name-2024, not a token
            kinds.append(kind)
            return REMOVED
        clean = rx.sub(repl, clean)
    clean = re.sub(r'\[REDACTED[^\]\n]{0,30}\]', REMOVED, clean)
    return clean, sorted(set(kinds))


def mentions(prompt, keywords):
    found = []
    for label, patterns in keywords.items():
        flags = 0 if label in CASE_SENSITIVE_LABELS else re.IGNORECASE
        try:
            hit = any(re.search(p, prompt, flags) for p in patterns)
        except (re.error, TypeError):
            sys.exit('the --keywords file has a pattern that is not a valid regular expression under "%s"' % label)
        if hit:
            found.append(label)
    for m in re.finditer(r"`([a-z0-9][a-z0-9\-]{2,})`\s+skill", prompt):
        found.append("skill: %s" % m.group(1))
    for m in re.finditer(r"\bmcp__([A-Za-z0-9_\-]+?)__", prompt):
        found.append("connector tools: %s" % m.group(1))
    seen, out = set(), []
    for item in found:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def fence_for(text):
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", text)), default=0)
    return "`" * max(4, longest + 1)


def kickoff(project, names):
    return (
        "SCHEDULED TASKS: %s. I'm moving this project's scheduled tasks from my old Claude account. " % project
        + "The setup pack is attached (Scheduled task setup pack.md); it has each task's exact prompt and schedule. "
        "Recreate these tasks in THIS project, one at a time, with me: %s.\n" % ', '.join(names)
        + "For each task:\n"
        "1. Show me its name, schedule and any change the pack says it needs, and wait for my go.\n"
        "2. Check that the connectors and skill it uses answer in this project (read-only checks only).\n"
        "3. Create it in this project with the exact prompt and schedule from the pack, plus only the changes listed there. Do not run it.\n"
        "4. Confirm it shows on this project's page under Scheduled. If you cannot create it from this chat, say so and walk me through creating it on the project page.\n"
        + KICKOFF_END
    )


KICKOFF_END = (
    "When all are created, list each one with its first run time, and remind me that each old task has to be paused in my old "
    "account before that time. Then ask me, task by task, whether it should run without approval prompts and which connector "
    "tools it may always use; I will set those myself to match what the old task had, and not wider. Tell me that a task left "
    "on approval will wait for me at every run. Change nothing else."
)


def kickoff_outside(names):
    """The kickoff message for tasks that belong to no project. They are the easiest to forget: no project page lists them."""
    return (
        "SCHEDULED TASKS outside projects. I'm moving scheduled tasks from my old Claude account. "
        "The setup pack is attached (Scheduled task setup pack.md); it has each task's exact prompt and schedule. "
        "Recreate these tasks with me, one at a time, attached to no project: %s.\n" % ', '.join(names)
        + "For each task:\n"
        "1. Show me its name, schedule and any change the pack says it needs, and wait for my go.\n"
        "2. Check that the connectors and skill it uses answer here (read-only checks only).\n"
        "3. Create it with the exact prompt and schedule from the pack, plus only the changes listed there, in no project. Do not run it.\n"
        "4. Confirm it shows on the Scheduled page. If you cannot create it from this chat, say so and walk me through creating it on that page.\n"
        + KICKOFF_END
    )


def names_list(values):
    out = []
    for v in values or []:
        out.append(v.strip())                        # a whole value may itself be a name that contains a comma
    return [x for x in out if x]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("routines_json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tasks-page")
    ap.add_argument("--projects")
    ap.add_argument("--mapping-dir")
    ap.add_argument("--last", action="append")
    ap.add_argument("--keywords")
    ap.add_argument("--export-date", default="")
    args = ap.parse_args(argv)
    X, br = load('exportlib'), load('build_restore')
    if os.path.exists(args.out):
        sys.exit("REFUSED: %s exists. A pack is not written over (the owner may have notes in it). Build to a new name." % args.out)

    routines = X.load_routines(args.routines_json)
    for r in routines:
        if not isinstance(r.get("name"), str) or "prompt" not in r:
            sys.exit("A task in routines.json has no 'name' or no 'prompt'. The export format may have changed. "
                     "Open the file and check before going on.")
        if not re.sub(r"[\s\u00ad\u200b-\u200f\u2060-\u2064\ufeff]", "", r["name"]):
            r["name"] = "(unnamed task %s)" % (r.get("routine_id") or "without an ID")   # so no heading or list is left empty
    active = [r for r in routines if X.is_enabled(r)]
    ended = [r for r in routines if not X.is_enabled(r)]
    projects = X.load_recorded(args.projects) if args.projects else {}
    keywords = X.load_json(args.keywords) if args.keywords else DEFAULT_KEYWORDS
    if not isinstance(keywords, dict) or not all(isinstance(v, list) for v in keywords.values()):
        sys.exit('the --keywords file should hold {"Label": ["regex", ...]}')
    pages = page_files(X, args.mapping_dir)
    old_ids = old_project_ids(projects, pages)

    # what the pages say: the tasks page first, then the project pages that list a task
    page_by_id, page_by_name = {}, {}
    if args.tasks_page:
        page = X.load_json(args.tasks_page)
        for t in X.dicts(page.get("tasks") if isinstance(page, dict) else page):
            if t.get("id"):
                page_by_id[str(t["id"])] = t
            if isinstance(t.get("name"), str) and t["name"].strip():
                page_by_name.setdefault(t["name"].strip(), []).append(t)
    proj_by_id, proj_by_name = {}, {}
    for d in pages:
        for t in X.dicts(d.get("scheduled_tasks")):
            if t.get("id"):
                proj_by_id.setdefault(str(t["id"]), set()).add(d["project"])
            if isinstance(t.get("name"), str) and t["name"].strip():
                proj_by_name.setdefault(t["name"].strip(), set()).add(d["project"])
    name_count = {}
    for r in active:
        name_count[r["name"].strip()] = name_count.get(r["name"].strip(), 0) + 1

    tasks, seen_page_rows = [], set()
    for r in active:
        name = r["name"].strip()
        rid = str(r.get("routine_id") or r.get("id") or "")
        attention = []
        page_row = page_by_id.get(rid) if rid else None
        if page_row is None and name_count[name] == 1 and len(page_by_name.get(name, [])) == 1:
            page_row = page_by_name[name][0]
        project = UNKNOWN
        if page_row is not None:
            seen_page_rows.add(id(page_row))
            project = X.one_line(page_row.get("project")) or ''
        if not project or project == UNKNOWN:
            from_pages = proj_by_id.get(rid) or (proj_by_name.get(name) if name_count[name] == 1 else None) or set()
            if len(from_pages) == 1:
                project = sorted(from_pages)[0]
            elif len(from_pages) > 1:
                project = UNKNOWN
                attention.append("More than one project page lists this task (%s). Read its project from the source account." % ", ".join(sorted(from_pages)))
            elif page_row is not None:
                project = NO_PROJECT
        if project == UNKNOWN and name_count[name] > 1 and not attention:
            attention.append("%d tasks share this name and the pages do not tell them apart by ID. Read each one's project from the source account."
                             % name_count[name])
        if args.tasks_page and page_row is None and name_count[name] == 1:
            attention.append("This task is in the export but was not found on the scheduled tasks page. Check that it still exists before recreating it.")
        readable, raw = describe_schedule(X, r.get("schedule"))
        if page_row and page_row.get("schedule"):
            readable = X.one_line(page_row["schedule"])
        prompt = r.get("prompt") if isinstance(r.get("prompt"), str) else ""
        prompt = X.fix_text(prompt).replace("\r\n", "\n").replace("\r", "\n")
        if r.get("prompt_withheld") or not prompt.strip():
            attention.append("The export has no prompt for this task. Copy it from the live task in the source account.")
        clean, kinds = scrub_secrets(br, prompt)
        if kinds:
            attention.append("The prompt contained something shaped like a secret (" + ", ".join(kinds) +
                             "). It was replaced in this pack. If it was a secret, the owner supplies it by hand, and it should not live in a "
                             "task prompt at all if that can be avoided. If it was the ID of a document or folder, copy it from the live task.")
        for uid in sorted(set(m.group(0).lower() for m in UUID_RE.finditer(prompt))):
            if uid in old_ids:
                entry, _ = X.recorded_for(projects, old_ids[uid], uid) if projects else (None, '')
                new_id = X.project_id(entry.get("url")) if entry else ''
                if new_id:
                    attention.append("The prompt contains the OLD project ID of \"%s\" (%s). In the destination account use %s "
                                     "(confirm the path exists there before saving the task)." % (old_ids[uid], uid, new_id))
                else:
                    attention.append("The prompt contains the OLD project ID of \"%s\" (%s). Replace it with that project's ID in the destination account."
                                     % (old_ids[uid], uid))
            else:
                attention.append("The prompt contains an ID (%s). If it belongs to the old account (a project, a chat, a file), it will not exist in the destination account." % uid)
        tasks.append({"name": name, "project": project, "readable": readable, "raw": raw, "schedule": r.get("schedule"),
                      "old_id": (page_row or {}).get("id") or rid, "prompt": clean, "mentions": mentions(prompt, keywords),
                      "attention": attention})

    last = names_list(args.last)
    task_names = {t["name"] for t in tasks}
    last = [n for v in last for n in ([v] if v in task_names else [x.strip() for x in v.split(",") if x.strip()])]
    unknown_last = [n for n in last if n not in task_names]
    if unknown_last:
        sys.exit('UNKNOWN TASK NAME given with --last: %s. Active tasks in the export: %s\nNothing was written.'
                 % ('; '.join(unknown_last), '; '.join(sorted(task_names, key=str.lower))))
    only_on_page = [t for rows_ in page_by_name.values() for t in rows_ if id(t) not in seen_page_rows
                    and str(t.get("state") or "").lower() not in ("paused", "ended", "disabled", "completed")]

    def sort_key(t):
        once = isinstance(t["schedule"], dict) and t["schedule"].get("run_once_at") and not t["schedule"].get("cron")
        kind = 1 if t["raw"] == "manual" else (2 if once else 0)
        group = 2 if t["project"] == UNKNOWN else (1 if t["project"] == NO_PROJECT else 0)
        return (1 if t["name"] in last else 0, group, t["project"].lower(), kind, t["name"].lower())
    tasks.sort(key=sort_key)

    by_project = {}
    for t in tasks:
        by_project.setdefault(t["project"], []).append(t)

    L = []
    L.append("# Scheduled task setup pack")
    L.append("")
    src = "the export of %s" % args.export_date if args.export_date else "the data export"
    L.append("Source: the source account's scheduled tasks as of %s: %d active. " % (src, len(tasks))
             + "Prompts are copied word for word unless a task is listed under \"Needs attention\". "
             "If a task was edited after that export, compare it with the live task before copying.")
    L.append("")
    L.append("## How to use this pack")
    L.append("")
    L.append("1. In the destination account, open a new chat INSIDE the project named in a kickoff message below "
             "(for \"Tasks in no project\": a new chat outside any project).")
    L.append("2. Attach this file to the chat. Do not add it to the project's files.")
    L.append("3. Paste that project's kickoff message.")
    L.append("4. Before each new task's first run, pause the old task in the source account.")
    L.append("")
    L.append("## Rules for the switch")
    L.append("")
    L.append("- Create a task only after its project's files, folders and connectors are in place in the destination account.")
    L.append("- Whether a task runs without approval prompts, and which connector tools it may always use, is the owner's decision, task by task. "
             "Match what the old task had and do not widen it. A task left on approval waits for the owner at every run.")
    L.append("- Switch on a real cycle: pause the old task before its next slot, let the new one run, review the result as usual. If it fails, run the old one by hand once. Leave the old one paused. Never delete it.")
    L.append("- Never let both accounts run the same job in the same cycle. Jobs that send, file or move things move last, together, on a night the owner picks.")
    L.append("- A task tied to where the owner works day to day (a morning reminder, for example) moves on the day they start working in the destination account.")
    L.append("")
    L.append("## Kickoff messages")
    L.append("")
    L.append("Tasks are created from a chat inside their own project so they keep that project's context.")
    L.append("")
    for project, items in by_project.items():
        names = [t["name"] for t in items if t["name"] not in last]
        later = [t["name"] for t in items if t["name"] in last]
        if project == NO_PROJECT:
            L.append("### Tasks in no project (%d)" % len(items))
            L.append("")
            L.append("These belong to no project, so no project page will remind anyone of them. Open a new chat outside any project, "
                     "attach this file and paste:")
            L.append("")
            L.append("```")
            L.append(kickoff_outside(names + later))
            L.append("```")
            L.append("")
            continue
        if project == UNKNOWN:
            L.append("### Project not known (%d)" % len(items))
            L.append("")
            L.append("Read each task's project from the source account's scheduled tasks page before creating it: " + ", ".join(names + later) + ".")
            L.append("")
            continue
        if names:
            L.append("### %s (%d task%s)" % (project, len(names), 's' if len(names) != 1 else ''))
            L.append("")
            L.append("```")
            L.append(kickoff(project, names))
            L.append("```")
            L.append("")
        if later:
            L.append("### %s, moved last (%d task%s)" % (project, len(later), 's' if len(later) != 1 else ''))
            L.append("")
            L.append("Use this one only on the night the owner picks for these jobs, with the old tasks paused first.")
            L.append("")
            L.append("```")
            L.append(kickoff(project, later))
            L.append("```")
            L.append("")

    flagged = [t for t in tasks if t["attention"]]
    L.append("## Needs attention before creating")
    L.append("")
    if flagged:
        for t in flagged:
            for note in t["attention"]:
                L.append("- **%s**: %s" % (t['name'], note))
    else:
        L.append("Nothing was flagged.")
    if only_on_page:
        L.append("")
        L.append("On the scheduled tasks page but not among the export's active tasks (made or switched on after the export, or listed "
                 "under another name). Copy the prompt and schedule from the live task: "
                 + "; ".join(sorted({X.one_line(t.get("name")) for t in only_on_page})) + ".")
    L.append("")
    L.append("## Summary (suggested order)")
    L.append("")
    L.append("| # | Task | Project | Schedule | Mentions in the prompt (a hint, not a guarantee) |")
    L.append("|---|---|---|---|---|")

    def cell(text):
        return str(text).replace("|", "\\|")
    for i, t in enumerate(tasks, 1):
        L.append("| %d | %s | %s | %s (`%s`) | %s |" % (i, cell(t['name']), cell(t['project']), cell(t['readable']), cell(t['raw']),
                                                    ', '.join(t['mentions']) or 'none found'))
    L.append("")
    for i, t in enumerate(tasks, 1):
        fence = fence_for(t["prompt"])
        L.append("## %d. %s" % (i, t['name']))
        L.append("")
        L.append("- Project: %s" % t['project'])
        L.append("- Schedule: %s; raw `%s`" % (t['readable'], t['raw']))
        if t["old_id"]:
            L.append("- Old task ID: %s" % t['old_id'])
        L.append("- Mentions: %s" % (', '.join(t['mentions']) or 'none found'))
        for note in t["attention"]:
            L.append("- NEEDS ATTENTION: %s" % note)
        L.append("")
        L.append("Prompt (copy exactly):")
        L.append("")
        L.append(fence)
        L.append(t["prompt"].rstrip())
        L.append(fence)
        L.append("")
    L.append("## Not recreated")
    L.append("")
    if ended:
        L.append("%d ended or disabled tasks in the export need nothing: " % len(ended) +
                 "; ".join(sorted({str(r['name']) for r in ended})) + ".")
    else:
        L.append("The export has no ended or disabled tasks.")
    L.append("")
    X.write_text(args.out, "\n".join(L))

    print("%d active tasks in %d groups -> %s" % (len(tasks), len(by_project), args.out))
    for project, items in by_project.items():
        print("  %3d  %s" % (len(items), project))
    print("needs attention: %d task(s); ended or disabled, not recreated: %d" % (len(flagged), len(ended)))
    if only_on_page:
        print("on the scheduled tasks page but not among the export's active tasks: %d (listed in the pack)" % len(only_on_page))
    if not args.tasks_page and not pages:
        print("No --tasks-page and no --mapping-dir given: projects are not known. Read them from the source account's pages.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
