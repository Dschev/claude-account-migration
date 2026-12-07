#!/usr/bin/env python3
"""Check the scheduled tasks of the DESTINATION account against the tasks the source account had.

Usage: python3 verify_tasks.py SOURCE_ROUTINES_JSON DEST_ROUTINES_JSON [--report report.csv]

SOURCE_ROUTINES_JSON  routines.json from the export of the source account that the setup pack was built from
DEST_ROUTINES_JSON    routines.json from an export of the destination account

Tasks are matched by name: exactly, else without regard to letter case and spacing. Each task of the destination
account is used for one source task only, and among several of one name the one whose prompt and schedule fit
best is taken. For every task that was switched on in the source export, one of:
  same              a task of that name is switched on in the destination account with the same prompt and
                    the same schedule
  DIFFERS           a task of that name is switched on there, but its prompt or its schedule is not the same.
                    The detail says which, gives the number of prompt lines that differ (never the text: a
                    prompt can hold a key) and shows both schedules as the exports give them
  NOT COMPARED      a task of that name is switched on there, but an export withheld a prompt, or the source
                    task has no name. Compare it by hand
  OFF               the task is in the destination account but switched off or ended
  MISSING           no task of that name is left in the destination account. Two source tasks of one name need
                    two there
A differing prompt is often meant: the ID of the new project, a path that changed, a prompt rebuilt from a
newer file. A differing schedule can be the same time written with a time zone. So DIFFERS is a list to read
with both prompts side by side, not a verdict.
Listed as notes: tasks that only the destination account has (one that carries the name of a task already
matched is marked: it may have been created twice, and two switched-on copies run twice), and source tasks
that were already switched off.
Exit code 0: every active source task is "same" and no task was created twice. 3: something to read (DIFFERS,
NOT COMPARED, a possible double), nothing OFF or MISSING. 1: at least one is OFF or MISSING, or nothing could
be checked.
The schedule is read from the two fields the export had in December 2026 (cron and run_once_at).

A task made or changed in the source account after its export is not in SOURCE_ROUTINES_JSON. Take the source
export the setup pack was built from, and compare anything newer by hand against the pack.

Note: this script was written after the first migration, in which the one task of fourteen that belonged to no
project was never recreated and nobody noticed for two days. That gap was found with a throwaway comparison of
the setup pack against the new account's export. This script has only been run on made-up data so far: on a real
pair of exports, read its first result with care, and expect DIFFERS for tasks whose schedule gained a time zone
or whose prompt names the new project.
"""
import argparse
import difflib
import importlib.util
import os
import re
import sys
import unicodedata

# characters that cannot be seen: a task name that differs only by one of these is the same name
INVISIBLE = re.compile('[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff]')


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def loose(name):
    return re.sub(r'\s+', ' ', INVISIBLE.sub('', unicodedata.normalize('NFKC', str(name or '')))).strip().casefold()


def withheld(task):
    # seen as true/false; the words "true"/"false" are read the same way
    return str(task.get('prompt_withheld')).lower() == 'true'


def prompt_lines(text):
    return [line.rstrip() for line in str(text or '').replace('\r\n', '\n').replace('\r', '\n').strip().split('\n')]


def lines_differing(a, b):
    """How many lines of prompt a are not in prompt b, and the other way round."""
    gone = new = 0
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != 'equal':
            gone += a2 - a1
            new += b2 - b1
    return gone, new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('source_routines')
    ap.add_argument('dest_routines')
    ap.add_argument('--report', default='')
    a = ap.parse_args()
    X = lib()
    for p in (a.source_routines, a.dest_routines):
        if not os.path.isfile(p):
            sys.exit("NOTHING CHECKED: %s is not a file. Give the routines.json of each export." % p)
    src, dst = X.load_routines(a.source_routines), X.load_routines(a.dest_routines)
    active = [r for r in src if X.is_enabled(r)]
    if not active:
        sys.exit("NOTHING CHECKED: the source export holds no scheduled task that is switched on (%d task(s) in all)." % len(src))

    def bare(schedule):
        """A schedule without its empty fields; None when nothing is left."""
        if isinstance(schedule, dict):
            return {k: v for k, v in schedule.items() if v not in (None, '')} or None
        return schedule or None

    def fit(r, d):
        """How well destination task d fits source task r: switched on first, then same prompt, then same schedule."""
        return (X.is_enabled(d), prompt_lines(r.get('prompt')) == prompt_lines(d.get('prompt')), bare(r.get('schedule')) == bare(d.get('schedule')))

    rows, used, taken_names = [], set(), set()
    for r in active:
        name = INVISIBLE.sub('', str(r.get('name') or '')).strip()
        row = {'task': name or '(no name) %s' % str(r.get('routine_id') or ''), 'result': 'MISSING',
               'source_schedule': X.schedule_text(r.get('schedule')), 'dest_schedule': '',
               'prompt_lines_gone': '', 'prompt_lines_new': '', 'detail': ''}
        if not name:
            row['result'] = 'NOT COMPARED'
            row['detail'] = 'the source task has no name, so it cannot be looked up: compare it by hand'
            rows.append(row)
            continue
        free = [d for d in dst if id(d) not in used]
        cands = [d for d in free if str(d.get('name') or '').strip() == name] or [d for d in free if loose(d.get('name')) == loose(name)]
        # (an exact name first, so that "Report" and "report" pair up the right way round when both exist)
        if cands:
            d = max(cands, key=lambda x: fit(r, x))     # the first of equals: max keeps the earliest
            used.add(id(d))
            taken_names.add(loose(name))
            on = X.is_enabled(d)
            row['dest_schedule'] = X.schedule_text(d.get('schedule'))
            notes, differs, unread = [], False, False
            if withheld(r) or withheld(d):
                unread = True
                notes.append('an export withheld the prompt, so the prompts could not be compared: compare them by hand')
            elif not str(r.get('prompt') or '').strip() or not str(d.get('prompt') or '').strip():
                unread = True
                notes.append('an export holds no prompt for this task, so the prompts could not be compared: compare them by hand')
            else:
                gone, new = lines_differing(prompt_lines(r.get('prompt')), prompt_lines(d.get('prompt')))
                row['prompt_lines_gone'], row['prompt_lines_new'] = gone, new
                if gone or new:
                    differs = True
                    notes.append('prompt: %d line(s) of the source prompt are not in the new one, %d line(s) are new' % (gone, new))
            if row['source_schedule'] != row['dest_schedule']:
                differs = True
                notes.append('schedule: "%s" in the source account, "%s" in the destination account'
                             % (row['source_schedule'] or 'none (run by hand)', row['dest_schedule'] or 'none (run by hand)'))
            elif bare(r.get('schedule')) != bare(d.get('schedule')):
                differs = True
                notes.append('schedule: the two entries differ in a field this script does not read: compare them by hand')
            row['result'] = 'OFF' if not on else ('DIFFERS' if differs else ('NOT COMPARED' if unread else 'same'))
            if not on:
                notes.insert(0, 'switched off or ended in the destination account')
            row['detail'] = '; '.join(notes)
        elif loose(name) in taken_names:
            row['detail'] = 'the source account has more tasks of this name than the destination account'
        rows.append(row)
    extra = [r for r in dst if id(r) not in used]
    doubles = [r for r in extra if X.is_enabled(r) and loose(r.get('name')) in taken_names]
    was_off = [r for r in src if not X.is_enabled(r)]
    c = {}
    for row in rows:
        c[row['result']] = c.get(row['result'], 0) + 1
    if a.report:
        X.write_csv(a.report, ['task', 'result', 'source_schedule', 'dest_schedule', 'prompt_lines_gone', 'prompt_lines_new', 'detail'],
                    rows + [{'task': str(r.get('name') or ''), 'result': 'extra', 'source_schedule': '', 'dest_schedule': X.schedule_text(r.get('schedule')),
                             'prompt_lines_gone': '', 'prompt_lines_new': '',
                             'detail': 'only in the destination account (%s)%s' % (
                                 'switched on' if X.is_enabled(r) else 'switched off',
                                 '; a task of this name is already matched: created twice?' if loose(r.get('name')) in taken_names else '')}
                            for r in extra],
                    backup=False)
    print("tasks switched on in the source account: %d   " % len(rows) + "   ".join("%s: %d" % kv for kv in sorted(c.items())))
    for row in rows:
        if row['result'] != 'same':
            print("  %-13s %-44s %s" % (row['result'], row['task'][:44], row['detail']))
    print("tasks only in the destination account: %d" % len(extra))
    for r in extra[:40]:
        print("  - %s (%s)%s" % (str(r.get('name') or '(no name)')[:70], 'switched on' if X.is_enabled(r) else 'switched off',
                               '  <- a task of this name is already matched: created twice?' if loose(r.get('name')) in taken_names else ''))
    if doubles:
        print("POSSIBLE DOUBLES: %d task(s) are switched on in the destination account under a name that is already matched."
              " Two switched-on copies of one job run twice." % len(doubles))
    if was_off:
        print("source tasks that were already switched off or ended, not compared: %d" % len(was_off))
    if a.report:
        print("report written to %s" % a.report)
    bad = c.get('MISSING', 0) + c.get('OFF', 0)
    sys.exit(1 if bad else (3 if c.get('DIFFERS', 0) or c.get('NOT COMPARED', 0) or doubles else 0))


if __name__ == '__main__':
    main()
