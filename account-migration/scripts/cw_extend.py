#!/usr/bin/env python3
"""Shift an existing session capture when earlier history turned up after it was captured.

Usage: python3 cw_extend.py SESSION_DIR NEW_N FIRST_K FIRST_SHA LAST_K LAST_SHA

  NEW_N      the final message count N after loading from the top until it stops growing
  FIRST_K    the NEW message number of the OLD message 1
  FIRST_SHA  the sha that the WINDOW or CHUNK snippet returns for message FIRST_K now
  LAST_K     the NEW message number of the OLD last message. It must be FIRST_K + old n - 1
  LAST_SHA   the sha the page returns for message LAST_K now

Two messages are checked, the old first and the old last, because one alone can mislead: a short message such
as "yes" can occur twice in a session and would match at the wrong place.

shift = FIRST_K - 1. If the session also grew at the END, NEW_N is larger than old n + shift; those tail
messages are captured too.

The script reads and checks everything before it changes anything. It refuses unless every old chunk file can
be read, FIRST_SHA equals the sha of the old message 1 and LAST_SHA equals the sha of the old last message.
Then it writes a new folder with every old chunk file renumbered by the shift (file name and "k" inside) and
n in meta.json set to NEW_N, moves the old folder to SESSION_DIR.pre-extend-<time>, and puts the new folder
in its place. Messages 1..shift are then captured as usual. Nothing is deleted.
"""
import importlib.util
import json
import os
import shutil
import sys
import time


def load(name):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py')
    if not os.path.exists(p):
        sys.exit("%s.py must sit next to this script (looked for %s). Copy the whole scripts folder." % (name, p))
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def refuse(why):
    sys.exit('REFUSED: %s Nothing was changed.' % why)


def whole(s, name):
    if not s.isdigit():
        sys.exit('%s must be a whole number, got: %s' % (name, s))
    return int(s)


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) != 7:
        sys.exit(__doc__)
    X, asm = load('exportlib'), load('cowork_assemble')
    d = sys.argv[1].rstrip('/\\')
    new_n, first_k, last_k = whole(sys.argv[2], 'NEW_N'), whole(sys.argv[3], 'FIRST_K'), whole(sys.argv[5], 'LAST_K')
    first_sha, last_sha = sys.argv[4].strip().lower(), sys.argv[6].strip().lower()
    meta, old_n, chunks, why = asm.read_session(X, d)
    if why:
        refuse(why + '.')
    if old_n < 1:
        refuse('meta.json says the old capture has %d messages.' % old_n)
    delta = first_k - 1  # how many earlier messages appeared
    if delta <= 0:
        refuse('there is nothing to shift: FIRST_K must be greater than 1.')
    if last_k != first_k + old_n - 1:
        refuse('the old capture has %d messages, so its last message must now be number %d (FIRST_K + old n - 1), not %d. '
               'If the page does not show the old last message there, messages were added or removed in between: '
               'capture the session again from the start.' % (old_n, first_k + old_n - 1, last_k))
    if new_n < old_n + delta:
        refuse('NEW_N %d is smaller than old n + shift (%d); read N again.' % (new_n, old_n + delta))
    bad = [(name, c) for name, c in chunks if not isinstance(c, dict) or not str(c.get('k', '')).isdigit() or 'sha' not in c]
    if bad:
        refuse('%s is not a readable chunk file (%s). Write it again from the page first.'
               % (bad[0][0], bad[0][1] if not isinstance(bad[0][1], dict) else 'k or sha is missing'))
    sha_of = {}
    for name, c in chunks:
        sha_of.setdefault(int(c['k']), str(c['sha']).lower())
    if 1 not in sha_of or old_n not in sha_of:
        refuse('the old capture holds no chunk file for its message 1 or its message %d.' % old_n)
    if sha_of[1] != first_sha:
        refuse('the sha of the old message 1 does not match the page message at number %d. Do not extend; find the right '
               'number, or capture the session again from the start.' % first_k)
    if sha_of[old_n] != last_sha:
        refuse('the old first message matches at number %d, but the old last message does not match the page message at '
               'number %d. The first match was probably a repeated short message. Find the right numbers, or capture the '
               'session again from the start.' % (first_k, last_k))
    stamp = time.strftime('%H%M%S')
    tmp, bak = d + '.extending-' + stamp, d + '.pre-extend-' + stamp
    if os.path.exists(tmp) or os.path.exists(bak):
        refuse('%s or %s already exists; wait a second and run the command again.' % (tmp, bak))
    os.makedirs(tmp)
    for name, c in chunks:
        c = dict(c, k=int(c['k']) + delta)
        cc = name.split('_c', 1)[1]
        with open(os.path.join(tmp, "m%04d_c%s" % (c['k'], cc)), 'w', encoding='utf-8') as fh:
            json.dump(c, fh, ensure_ascii=True)
    for name in sorted(os.listdir(d)):
        m = asm.NOTE_FILE.match(name)
        if m:
            shutil.copy(os.path.join(d, name), os.path.join(tmp, 'm%04d_note.txt' % (int(m.group(1)) + delta)))
    meta['n'] = new_n
    meta['captured_at'] = str(meta.get('captured_at', '')) + ' (extended by %d earlier messages)' % delta
    with open(os.path.join(tmp, 'meta.json'), 'w', encoding='utf-8') as fh:
        json.dump(meta, fh, ensure_ascii=True, indent=1)
    os.replace(d, bak)
    try:
        os.replace(tmp, d)
    except OSError as e:
        os.replace(bak, d)
        sys.exit('REFUSED: could not put the new folder in place (%s). The old capture is back where it was; the '
                 'renumbered copy is in %s.' % (e, tmp))
    tail = list(range(old_n + delta + 1, new_n + 1))
    extra = ' and %d..%d (new messages at the end)' % (tail[0], tail[-1]) if tail else ''
    print('EXTENDED: old n %d -> new n %d; renumbered by +%d; now capture messages 1..%d%s; old folder kept as %s'
          % (old_n, new_n, delta, delta, extra, bak))


if __name__ == '__main__':
    main()
