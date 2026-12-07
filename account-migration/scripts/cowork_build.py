#!/usr/bin/env python3
"""Build restore part files from captured Cowork sessions and add them to the restore work list.

Usage: python3 cowork_build.py CAPTURE_DIR RESTORE_DIR [--user-name NAME] [--title-prefix "(Cowork) "]
                               [--part-max 36000] [--chat-max 150000]

CAPTURE_DIR  the capture folder: worklist.csv (see cw.py) and <project folder>/<session id>/ chunk folders
RESTORE_DIR  the folder made by build_restore.py (holds control.csv)
build_restore.py, cowork_assemble.py and exportlib.py must sit next to this script.

For every session whose status is "captured" and that is not in control.csv yet, the script writes
RESTORE_DIR/<project>/cowork/<title> <code>[ part k of n].md and adds pending rows to control.csv. The part
format is the one build_restore.py uses: header, messages, and the line ENDMARK-<code>-<k>of<n> last. The
restore then follows the ordinary chat restore procedure.

Every session is checked first, with the same checks cowork_assemble.py runs: every chunk against its page
hash, every message against its length and hash, and all messages 1..n present. A session that does not pass
is refused and nothing is written for it.

What is changed in the captured text: a line that reads exactly "Claude responded" (a label the page puts
before tool summaries) is dropped from Claude's turns, and secret-shaped values are replaced as in every
restored record. The script prints how many label lines it dropped.

--user-name   label for the owner's turns. The capture snippets label them "User".
"""
import argparse
import hashlib
import importlib.util
import os
import re
import sys

# Private-use glyphs (icons) and invisible marks the page mixes into text; odd spaces become plain spaces.
# The capture snippets already remove these; this is a second net. Built from numbers on purpose: literal
# invisible characters do not survive copying.
JUNK = re.compile('[%s-%s%s%s%s%s]' % (chr(0xE000), chr(0xF8FF), chr(0x200B), chr(0x2060), chr(0xFEFF), chr(0x00AD)))
ODD_SPACES = re.compile('[%s%s%s]' % (chr(0x00A0), chr(0x202F), chr(0x2007)))
LABEL = re.compile(r'(?m)^Claude responded\n')
NEED_WL = ['project', 'session_id', 'title', 'status']


def load(name):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py')
    if not os.path.exists(p):
        sys.exit("%s.py must sit next to this script (looked for %s). Copy the whole scripts folder." % (name, p))
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def clean(X, t, speaker):
    """(text, number of label lines dropped)"""
    t = X.fix_text(ODD_SPACES.sub(' ', JUNK.sub('', t)))
    dropped = 0
    if speaker == 'Claude':
        t, dropped = LABEL.subn('', t)
    return t.strip(), dropped


def header(title, sid, project, n_msgs, k, n):
    if k == 1:
        hdr = ["# %s" % title + (" (record part 1 of %d)" % n if n > 1 else ''), "",
               "RESTORED RECORD of a Cowork session from my previous Claude account, captured word for word from the page.",
               "- Original session ID: %s" % sid, "- Project: %s" % project,
               "- Messages: %d" % n_msgs,
               "- Tool steps appear only as the one-line summaries the page showed. Files the session made or received are not included."]
        if n > 1:
            hdr.append("- This file is part 1 of %d of the record." % n)
        hdr += ["- Facts and numbers here are as of when the session ran and may be out of date.", "", "---", "", ""]
    else:
        hdr = ["# %s (record part %d of %d)" % (title, k, n), "",
               "Continuation of the restored Cowork record. Original session ID: %s" % sid, "", "---", "", ""]
    return "\n".join(hdr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('capture_dir')
    ap.add_argument('restore_dir')
    ap.add_argument('--user-name', default='User')
    ap.add_argument('--title-prefix', default='(Cowork) ')
    ap.add_argument('--part-max', type=int, default=36000)
    ap.add_argument('--chat-max', type=int, default=150000)
    a = ap.parse_args()
    X, br, asm = load('exportlib'), load('build_restore'), load('cowork_assemble')
    if a.part_max < br.PART_MIN:
        sys.exit("--part-max must be at least %d: every part carries a header and an end marker." % br.PART_MIN)
    user_name = X.one_line(a.user_name) or 'User'
    ctl = os.path.join(a.restore_dir, 'control.csv')
    wl_path = os.path.join(a.capture_dir, 'worklist.csv')
    if not os.path.isfile(wl_path):
        sys.exit("no worklist.csv in %s. The first argument is the capture folder." % a.capture_dir)
    _, wl_all = X.read_csv(wl_path, NEED_WL, 'session work list')
    wl = [r for r in wl_all if r['status'] == 'captured']
    if os.path.exists(ctl):
        _, rows0 = X.read_csv(ctl, br.COLS)      # stops here, before anything is written, if it cannot be read
        have = {r['chat_uuid'] for r in rows0}
    else:
        have = set()
    built, report, refused, red_total, labels = [], [], [], 0, 0
    for r in wl:
        sid, project = r['session_id'], r['project']
        if sid in have:
            continue
        if not asm.SESSION_ID.match(sid):
            refused.append((sid, project, 'not a session ID (letters, digits, _ and - only)'))
            continue
        d = os.path.join(a.capture_dir, X.folder_name(project), sid)
        meta, n_meta, chunks, why = asm.read_session(X, d)
        if why:
            refused.append((sid, project, why))
            continue
        probs, texts, spk = asm.check_session(n_meta, chunks)
        if probs:
            refused.append((sid, project, '%d problem(s), first: %s' % (len(probs), probs[0])))
            continue
        title = X.one_line(X.fix_text(str(meta.get('title') or r.get('title') or ''))) or '(untitled)'
        code = hashlib.sha1(sid.encode()).hexdigest()[:8]
        blocks, red = [], 0
        for k in sorted(texts):
            body, dropped = clean(X, texts[k], spk[k])
            labels += dropped
            nf = os.path.join(d, 'm%04d_note.txt' % k)
            if os.path.exists(nf):
                with open(nf, encoding='utf-8-sig', errors='replace') as fh:
                    note = X.one_line(fh.read())
                if note:
                    body = (body + '\n\n' if body else '') + '[%s]' % note
            if not body:
                body = br.NO_TEXT
            body, x = br.scrub(body)
            red += x
            who = user_name if spk[k] == 'User' else X.one_line(spk[k]) or 'Unknown speaker'
            blocks.append(('## %s' % who, [], body))
        red_total += red
        h_title = title if len(title) <= 300 else title[:200] + ' ...'
        head_room = max(700, len(header(h_title, sid, project, len(texts), 1, 999)) + 60)
        units = br.block_units(blocks, a.part_max - head_room)
        parts = br.pack(units, a.part_max - head_room)
        n = len(parts)
        groups = br.group_parts(parts, a.chat_max)
        G = len(groups)
        pdir = os.path.join(a.restore_dir, br.safe_name(project, 60), 'cowork')
        base = "%s %s" % (br.safe_name(title), code)
        session_rows, files = [], []
        for gi, g in enumerate(groups, 1):
            new_title = "%s%s" % (a.title_prefix, title) + (" (%d of %d)" % (gi, G) if G > 1 else '')
            for pos, i in enumerate(g):
                k = i + 1
                mark = "ENDMARK-%s-%dof%d" % (code, k, n)
                text = header(h_title, sid, project, len(texts), k, n) + "\n\n".join(parts[i]) + "\n\n%s\n" % mark
                fp = os.path.join(pdir, base + (" part %d of %d" % (k, n) if n > 1 else '') + ".md")
                files.append((fp, text))
                row = {c: '' for c in br.COLS}
                row.update({'project': project, 'chat_uuid': sid, 'title': br.cell("%s%s" % (a.title_prefix, title)),
                            'group': "%d of %d" % (gi, G), 'part': "%d of %d" % (k, n), 'first_in_chat': 'yes' if pos == 0 else 'no',
                            'file': br.rel(fp, a.restore_dir), 'chars': len(text), 'endmark': mark,
                            'new_title': new_title, 'status': 'pending',
                            'notes': 'COWORK capture' + ('; %d redactions' % red if red and k == 1 else '')})
                session_rows.append(row)
        built.append((session_rows, files))
        report.append((project, title, len(texts), n, G, red))
    new = []
    if built:
        os.makedirs(a.restore_dir, exist_ok=True)
        with X.locked(ctl):
            cols, rows = X.read_csv(ctl, br.COLS) if os.path.exists(ctl) else (list(br.COLS), [])
            have = {r['chat_uuid'] for r in rows}
            order = max([int(r['order']) for r in rows if r['order'].isdigit()] or [0])
            for session_rows, files in built:
                if session_rows[0]['chat_uuid'] in have:
                    continue                          # added by another run in the meantime
                for fp, text in files:
                    X.write_text(fp, text)
                for row in session_rows:
                    order += 1
                    row['order'] = order
                    rows.append({c: row.get(c, '') for c in cols})
                    new.append(row)
            if new:
                X.write_csv(ctl, cols, rows)          # the list before this change is kept as control.csv.bak
    for p, t, m, n, G, red in report:
        print('%-26s | %-48s | msgs %4d | parts %3d | chats %d | redactions %d' % (p[:26], t[:48], m, n, G, red))
    print('sessions', len(report), 'new rows', len(new), 'total chars', sum(r['chars'] for r in new), 'redactions', red_total)
    if labels:
        print('"Claude responded" label lines dropped from Claude\'s turns: %d' % labels)
    waiting = len(wl_all) - len(wl)
    if waiting:
        print('sessions in the capture list that are not marked captured (not built): %d' % waiting)
    for sid, p, why in refused:
        print('REFUSED %s (%s): %s. Run cowork_assemble.py on its folder and fix what it lists.' % (sid, p, why))
    sys.exit(1 if refused else 0)


if __name__ == '__main__':
    main()
