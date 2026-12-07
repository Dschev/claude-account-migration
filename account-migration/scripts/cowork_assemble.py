#!/usr/bin/env python3
"""Check and assemble one captured Cowork session.

Usage: python3 cowork_assemble.py SESSION_DIR

SESSION_DIR/meta.json            {"title", "session_id", "chat_url", "project", "captured_at", "n"}
SESSION_DIR/m<kkkk>_c<cc>.json   one result object from the page snippets each, copied literally:
                                 {"k", "speaker", "len", "sha", "start", "end", "chunk_sha", "chunk"}
                                 kkkk is the message number; cc only has to differ between the chunks of one
                                 message (00 for its first chunk, 01 for the next, and so on)
SESSION_DIR/m<kkkk>_note.txt     optional one-line note for a message that shows no text (attachment names)

Every chunk is checked against the SHA-256 the page computed for it, every message against the page's length
and SHA-256 for the whole message, and the messages 1..n must all be present. Only then is the readable record
written, next to the session folder: <title> <session id>.md. Otherwise the script lists what to redo.

The speaker of a message is not covered by the hashes, so the script warns when two neighbors have the same
speaker. Check those on the page.

cowork_build.py and cw_extend.py load this file for the same checks, so it must sit next to them.
"""
import collections
import hashlib
import importlib.util
import os
import re
import sys

LONE = re.compile('[%s-%s]' % (chr(0xD800), chr(0xDFFF)))
REPLACEMENT = chr(0xFFFD)
CHUNK_FILE = re.compile(r'^m(\d{4,})_c[A-Za-z0-9]+\.json$')
NOTE_FILE = re.compile(r'^m(\d{4,})_note\.txt$')
SESSION_ID = re.compile(r'^[A-Za-z0-9_-]{4,80}$')
FIELDS = ('k', 'speaker', 'len', 'sha', 'start', 'end', 'chunk_sha', 'chunk')


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sha(s):
    # the page hashes UTF-8 bytes; half of a character pair on its own becomes U+FFFD there, so do the same here
    return hashlib.sha256(LONE.sub(REPLACEMENT, s).encode('utf-8')).hexdigest()


def units(s):
    # page lengths count UTF-16 units (an emoji counts 2)
    return len(s.encode('utf-16-le', 'surrogatepass')) // 2


def join(chunks):
    """The chunks of one message as one text. A character pair cut in two by a chunk boundary is put together."""
    return ''.join(chunks).encode('utf-16-le', 'surrogatepass').decode('utf-16-le', 'surrogatepass')


def read_session(X, d):
    """(meta, n, [(file name, chunk object or error text)], '') for a session folder, or (None, 0, [], why)."""
    if not os.path.isdir(d):
        return None, 0, [], 'not a folder: %s' % d
    meta, why = X.try_json(os.path.join(d, 'meta.json'))
    if why or not isinstance(meta, dict):
        return None, 0, [], 'meta.json is missing or not a JSON object (%s)' % (why or 'wrong shape')
    try:
        n = int(meta.get('n'))
    except (TypeError, ValueError):
        return None, 0, [], 'meta.json has no whole number "n"'
    chunks = []
    for name in sorted(os.listdir(d)):
        if CHUNK_FILE.match(name):
            c, why = X.try_json(os.path.join(d, name))
            chunks.append((name, c if not why else why))
    return meta, n, chunks, ''


def check_session(n, chunks):
    """Check the chunk objects of one session. chunks is a list of (file name, object or error text).

    Returns (problems, texts, speakers): texts and speakers are keyed by message number and are complete
    only when problems is empty.
    """
    probs, by = [], {}
    if n < 1:
        return ['meta.json says the session has %d messages. The page was probably not loaded when N was read; '
                'read N again and fix meta.json' % n], {}, {}
    for b, c in chunks:
        if not isinstance(c, dict):
            probs.append('%s: not a complete result object (%s); write it again from a fresh read' % (b, c))
            continue
        need = [x for x in FIELDS if x not in c]
        if need:
            probs.append('%s: not a complete result object (missing %s); write it again from a fresh read' % (b, ", ".join(need)))
            continue
        try:
            k, start, end, length = int(c['k']), int(c['start']), int(c['end']), int(c['len'])
        except (TypeError, ValueError):
            probs.append('%s: k, start, end and len must be whole numbers; write it again from a fresh read' % b)
            continue
        if not isinstance(c['chunk'], str) or sha(c['chunk']) != c['chunk_sha']:
            probs.append('%s: chunk text does not match its page hash (copy error); write it again from a fresh CHUNK call '
                         '(K=%d, START=%d)' % (b, k, start))
            continue
        by.setdefault(k, []).append(dict(c, k=k, start=start, end=end, len=length))
    texts, spk = {}, {}
    for k in range(1, n + 1):
        cs = sorted(by.get(k, []), key=lambda c: c['start'])
        if not cs:
            probs.append('message %d: missing' % k)
            continue
        if len({(c['len'], c['sha']) for c in cs}) > 1:
            probs.append('message %d: chunks were read from different page states; redo all chunks of message %d' % (k, k))
            continue
        pos, ok = 0, True
        for c in cs:
            if c['start'] != pos:
                probs.append('message %d: gap or overlap at position %d (two chunk files may share a name, or one is missing)' % (k, pos))
                ok = False
                break
            pos = c['end']
        if not ok:
            continue
        t = join(c['chunk'] for c in cs)
        if units(t) != cs[0]['len']:
            probs.append('message %d: incomplete (%d of %d units); fetch the remaining chunks' % (k, units(t), cs[0]['len']))
        elif sha(t) != cs[0]['sha']:
            probs.append('message %d: the length is right but the text does not match the page hash of the whole message; '
                         'redo all chunks of message %d' % (k, k))
        else:
            texts[k] = t
            spk[k] = str(cs[0]['speaker'])
    extra = sorted(k for k in by if k > n or k < 1)
    if extra:
        probs.append('chunk files for message numbers outside 1..%d: %s. Read N again; if it grew, update meta.json and capture the rest'
                     % (n, extra))
    return probs, texts, spk


def session_id(d, meta):
    """The session ID: the folder's own name. A different or unusable ID in meta.json is not trusted for paths."""
    name = os.path.basename(os.path.abspath(d))
    return name if SESSION_ID.match(name) else ''


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    X = lib()
    d = sys.argv[1].rstrip('/\\')
    meta, n, chunks, why = read_session(X, d)
    if why:
        sys.exit('NOT ASSEMBLED. %s' % why)
    sid = session_id(d, meta)
    if not sid:
        sys.exit('NOT ASSEMBLED. The session folder must be named after the session ID (letters, digits, _ and -): %s' % d)
    probs, texts, spk = check_session(n, chunks)
    if probs:
        print('NOT ASSEMBLED. Problems:')
        for p in probs:
            print(' -', p)
        sys.exit(1)
    if str(meta.get('session_id') or '') != sid:
        print('NOTE: meta.json names session %r but the folder is %s. The folder name is used.' % (meta.get('session_id'), sid))
    same = [k for k in range(2, n + 1) if spk[k] == spk[k - 1]]
    if same:
        print('CHECK SPEAKER (not hash-protected): messages %s have the same speaker as the message before. '
              'Confirm on the page that each is right.' % same)
    who = collections.Counter(spk.values())
    title = X.one_line(X.fix_text(str(meta.get('title') or ''))) or 'untitled'
    out = os.path.join(os.path.dirname(os.path.abspath(d)), "%s %s.md" % (X.folder_name(title, 'untitled'), sid))
    counts = ", ".join("%d from %s" % (v, k) for k, v in sorted(who.items()))
    L = ["# %s\n\nCAPTURED COWORK SESSION from my previous Claude account (read from the page, not from an export).\n" % title,
         "- Session ID: %s\n- Chat URL in the previous account: %s\n- Project: %s\n- Captured: %s\n"
         % (sid, X.one_line(meta.get('chat_url')), X.one_line(meta.get('project')), X.one_line(meta.get('captured_at'))),
         "- Messages on the page: %d (%s), each checked by SHA-256 against the page\n" % (n, counts),
         "- Tool steps appear as the one-line summaries the page shows. Files the session made or received are not included.\n\n---\n\n"]
    for k in range(1, n + 1):
        note_f = os.path.join(d, 'm%04d_note.txt' % k)
        note = ''
        if os.path.exists(note_f):
            with open(note_f, encoding='utf-8-sig', errors='replace') as nf:
                note = X.one_line(nf.read())
        body = LONE.sub(REPLACEMENT, texts[k]).strip()
        if note:
            body = (body + '\n\n' if body else '') + '[%s]' % note
        L.append("## %s\n\n%s\n\n" % (spk[k], body))
    X.write_text(out, ''.join(L))
    print('ASSEMBLED %s  messages=%d (%s) chars=%d bytes=%d' % (out, n, counts, sum(len(t) for t in texts.values()), os.path.getsize(out)))


if __name__ == '__main__':
    main()
