# -*- coding: utf-8 -*-
"""Compile both sources with CPython 2.7 and rebuild the KO/EN MTMOD files.

    python2.7 Tools/build_release.py

Outputs (overwritten in place):
    Compiled/mod_TonymocchiChatTranslator_{KO,EN}.pyc
    Korean_UI/mod_TonymocchiChatTranslator_KO_1.7.1.mtmod
    English_UI/mod_TonymocchiChatTranslator_EN_1.7.1.mtmod

The MTMOD layout matches the previous releases: stored (uncompressed) ZIP,
meta.xml and res/ at the archive root, explicit directory entries.
"""
from __future__ import print_function

import io
import os
import py_compile
import sys
import time
import zipfile

if sys.version_info[:2] != (2, 7):
    sys.exit('Run this with CPython 2.7: the game loads 2.7 bytecode only.')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = '1.7.1'
PYC_NAME = 'mod_TonymocchiChatTranslator.pyc'
GUI_MODS = 'res/scripts/client/gui/mods/'
DICT_DIR = GUI_MODS + 'TonymocchiChatTranslator/'

META = {
    'KO': (u'tonymocchi.chattranslator.ko',
           u'Tonymocchi 채팅 번역기 - 한국어 설정',
           u'러시아어 전투 채팅을 한국어 또는 영어로 자동 번역하고, "/t 메시지"로 입력한 '
           u'내 채팅을 러시아어로 번역해 전송합니다. 내장 JSON 고정 번역 및 보호 사전을 지원합니다.'),
    'EN': (u'tonymocchi.chattranslator.en',
           u'Tonymocchi Chat Translator - English UI',
           u'Translates Russian battle chat into Korean or English, sends "/t message" '
           u'lines in Russian, and supports an embedded JSON glossary and preserve '
           u'dictionary.'),
}
OUT_DIR = {'KO': 'Korean_UI', 'EN': 'English_UI'}


def meta_xml(lang):
    mod_id, name, desc = META[lang]
    return (u'<?xml version="1.0" encoding="utf-8"?>\n'
            u'<root>\n'
            u'    <id>%s</id>\n'
            u'    <version>%s</version>\n'
            u'    <name>%s</name>\n'
            u'    <description>%s</description>\n'
            u'</root>\n' % (mod_id, VERSION, name, desc)).encode('utf-8')


def compile_source(lang):
    src = os.path.join(ROOT, 'Source', 'mod_TonymocchiChatTranslator_%s.py' % lang)
    dst = os.path.join(ROOT, 'Compiled', 'mod_TonymocchiChatTranslator_%s.pyc' % lang)
    py_compile.compile(src, dst, dfile='mod_TonymocchiChatTranslator.py',
                       doraise=True)
    with open(dst, 'rb') as handle:
        data = handle.read()
    if data[:4] != b'\x03\xf3\x0d\x0a':
        raise SystemExit('unexpected PYC magic in %s' % dst)
    return data


def build_mtmod(lang, pyc):
    with open(os.path.join(ROOT, 'Config', 'preserve_dictionary.json'), 'rb') as h:
        dictionary = h.read()
    stamp = time.localtime()[:6]
    entries = [
        ('meta.xml', meta_xml(lang)),
        ('res/', None),
        ('res/scripts/', None),
        ('res/scripts/client/', None),
        ('res/scripts/client/gui/', None),
        (GUI_MODS, None),
        (GUI_MODS + PYC_NAME, pyc),
        (DICT_DIR, None),
        (DICT_DIR + 'preserve_dictionary.json', dictionary),
    ]
    buf = io.BytesIO()
    archive = zipfile.ZipFile(buf, 'w', zipfile.ZIP_STORED)
    for name, data in entries:
        info = zipfile.ZipInfo(name, stamp)
        info.compress_type = zipfile.ZIP_STORED
        info.create_system = 0
        info.external_attr = 0x10 if data is None else 0
        archive.writestr(info, b'' if data is None else data)
    archive.close()
    out = os.path.join(ROOT, OUT_DIR[lang], 'mod_TonymocchiChatTranslator_%s_%s.mtmod' % (lang, VERSION))
    with open(out, 'wb') as handle:
        handle.write(buf.getvalue())
    return out


def main():
    for lang in ('KO', 'EN'):
        pyc = compile_source(lang)
        out = build_mtmod(lang, pyc)
        print('%s: pyc %d bytes -> %s' % (lang, len(pyc), os.path.relpath(out, ROOT)))


if __name__ == '__main__':
    main()
