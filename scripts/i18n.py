#!/usr/bin/env python3
"""
Translation helper for os-rtsphelper.

  i18n.py extract                 write lang/os-rtsphelper.pot from the sources
  i18n.py update                  add new strings to every lang/*.po (empty msgstr)
  i18n.py check                   fail if a .po misses or leaves a string untranslated
  i18n.py compile PO MO           compile a .po into a gettext .mo file

The plugin's own catalogue (gettext domain "os-rtsphelper") is installed in
/usr/local/share/locale/<lang>/LC_MESSAGES/os-rtsphelper.mo. Once the plugin is
part of opnsense/plugins these strings belong in opnsense/lang instead
(see docs/UPSTREAM.md).
"""

import glob
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
LANG = os.path.join(ROOT, 'lang')
POT = os.path.join(LANG, 'os-rtsphelper.pot')

# core strings shown by the plugin's API calls, where gettext() uses the
# plugin catalogue (see Translator::useDomain())
CORE_STRINGS = [
    'A value is required.',
    'Validation failed.',
    'Option [%s] not in list.',
    'None',
]


def _php_unescape(text, quote):
    if quote == "'":
        return text.replace("\\'", "'").replace('\\\\', '\\')
    return text.replace('\\"', '"').replace('\\\\', '\\')


def extract():
    found = {}

    def add(msg, where):
        msg = msg.strip()
        if msg:
            found.setdefault(msg, []).append(os.path.relpath(where, ROOT))

    for path in glob.glob(os.path.join(SRC, 'opnsense/mvc/app/controllers/OPNsense/RTSPHelper/forms/*.xml')):
        for el in ET.parse(path).getroot().iter():
            if el.tag in ('label', 'help', 'hint') and el.text:
                add(el.text, path)
    for path in glob.glob(os.path.join(SRC, 'opnsense/mvc/app/models/OPNsense/RTSPHelper/*.xml')):
        root = ET.parse(path).getroot()
        for el in root.iter():
            if el.tag == 'ValidationMessage' and el.text:
                add(el.text, path)
            if el.tag == 'OptionValues':
                for opt in el:
                    if opt.text:
                        add(opt.text, path)
    for path in glob.glob(os.path.join(SRC, 'opnsense/mvc/app/views/OPNsense/RTSPHelper/*.volt')):
        text = open(path, encoding='utf-8').read()
        for m in re.finditer(r"lang\._\(\s*'((?:[^'\\]|\\.)*)'", text):
            add(_php_unescape(m.group(1), "'"), path)
        for m in re.finditer(r'lang\._\(\s*"((?:[^"\\]|\\.)*)"', text):
            add(_php_unescape(m.group(1), '"'), path)
    php = glob.glob(os.path.join(SRC, 'opnsense/mvc/app/**/RTSPHelper/**/*.php'), recursive=True)
    php += glob.glob(os.path.join(SRC, 'etc/inc/plugins.inc.d/rtsphelper.inc'))
    for path in php:
        text = open(path, encoding='utf-8').read()
        for m in re.finditer(r"gettext\(\s*'((?:[^'\\]|\\.)*)'\s*\)", text):
            add(_php_unescape(m.group(1), "'"), path)
        for m in re.finditer(r'gettext\(\s*"((?:[^"\\]|\\.)*)"\s*\)', text):
            add(_php_unescape(m.group(1), '"'), path)
    for msg in CORE_STRINGS:
        add(msg, os.path.join(ROOT, 'scripts/i18n.py'))
    return found


def po_quote(text):
    return '"%s"' % text.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')


def po_unquote(text):
    out = []
    i = 0
    text = text[1:-1]
    while i < len(text):
        c = text[i]
        if c == '\\' and i + 1 < len(text):
            n = text[i + 1]
            out.append({'n': '\n', 't': '\t', '"': '"', '\\': '\\'}.get(n, n))
            i += 2
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def parse_po(path):
    """Return ({msgid: msgstr}, header) from a simple .po file."""
    entries = {}
    msgid = msgstr = None
    current = None

    def flush():
        if msgid is not None:
            entries[msgid] = msgstr or ''

    for line in open(path, encoding='utf-8'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('msgid '):
            flush()
            msgid, msgstr, current = po_unquote(line[6:]), None, 'id'
        elif line.startswith('msgstr '):
            msgstr, current = po_unquote(line[7:]), 'str'
        elif line.startswith('"'):
            if current == 'id':
                msgid += po_unquote(line)
            elif current == 'str':
                msgstr += po_unquote(line)
    flush()
    header = entries.pop('', '')
    return entries, header


def write_po(path, entries, header, refs=None):
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('msgid ""\nmsgstr ""\n')
        for line in header.splitlines(True):
            fh.write(po_quote(line) + '\n')
        for msgid in sorted(entries, key=str.lower):
            fh.write('\n')
            for ref in sorted(set((refs or {}).get(msgid, []))):
                fh.write('#: %s\n' % ref)
            fh.write('msgid %s\nmsgstr %s\n' % (po_quote(msgid), po_quote(entries[msgid])))


POT_HEADER = ('Project-Id-Version: os-rtsphelper\n'
              'MIME-Version: 1.0\n'
              'Content-Type: text/plain; charset=UTF-8\n'
              'Content-Transfer-Encoding: 8bit\n')


def compile_mo(po_path, mo_path):
    entries, header = parse_po(po_path)
    catalog = {k: v for k, v in entries.items() if v}
    catalog[''] = header or POT_HEADER
    keys = sorted(catalog)
    ids = b''
    strs = b''
    offsets = []
    for k in keys:
        kb, vb = k.encode('utf-8'), catalog[k].encode('utf-8')
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids += kb + b'\0'
        strs += vb + b'\0'
    n = len(keys)
    keystart = 7 * 4 + 16 * n
    valuestart = keystart + len(ids)
    koffsets, voffsets = [], []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    output = struct.pack('Iiiiiii', 0x950412de, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    output += struct.pack('%di' % len(koffsets), *koffsets)
    output += struct.pack('%di' % len(voffsets), *voffsets)
    output += ids + strs
    os.makedirs(os.path.dirname(os.path.abspath(mo_path)), exist_ok=True)
    with open(mo_path, 'wb') as fh:
        fh.write(output)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == 'extract':
        found = extract()
        os.makedirs(LANG, exist_ok=True)
        write_po(POT, {k: '' for k in found}, POT_HEADER, found)
        print('%d strings -> %s' % (len(found), os.path.relpath(POT, ROOT)))
        return 0
    if cmd == 'update':
        found = extract()
        for po in sorted(glob.glob(os.path.join(LANG, '*.po'))):
            entries, header = parse_po(po)
            merged = {k: entries.get(k, '') for k in found}
            write_po(po, merged, header, found)
            dropped = sorted(set(entries) - set(found))
            print('%s: %d strings, %d untranslated, %d obsolete removed'
                  % (os.path.basename(po), len(merged), sum(1 for v in merged.values() if not v), len(dropped)))
        return 0
    if cmd == 'check':
        found = extract()
        ok = True
        pos = sorted(glob.glob(os.path.join(LANG, '*.po')))
        if not pos:
            print('no translations in lang/')
            return 1
        for po in pos:
            entries, _ = parse_po(po)
            missing = [k for k in found if not entries.get(k)]
            for k in missing:
                print('%s: untranslated: %r (%s)' % (os.path.basename(po), k, ', '.join(found[k])))
            ok = ok and not missing
        return 0 if ok else 1
    if cmd == 'compile' and len(argv) == 4:
        compile_mo(argv[2], argv[3])
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
