# -*- coding: utf-8 -*-
"""Offline tests for the v1.7 "/t" outgoing translation.

Runs under CPython 2.7 with a stub of the Mir Tankov battle-chat classes
(BattleLayout.sendMessage -> _broadcast) and stubbed translation providers,
so no game client or network is needed.

    python2.7 Tests/test_outgoing.py [path/to/mod_TonymocchiChatTranslator_KO.py]
"""
from __future__ import print_function

import imp
import os
import shutil
import sys
import tempfile
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(
    sys.argv[1] if len(sys.argv) > 1 else
    os.path.join(HERE, '..', 'Source', 'mod_TonymocchiChatTranslator_KO.py'))


# ---------------------------------------------------------------- client stub
def _module(name):
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    parent, _, child = name.rpartition('.')
    if parent:
        setattr(sys.modules[parent], child, mod)
    return mod


for _name in ('messenger', 'messenger.gui', 'messenger.gui.Scaleform',
              'messenger.gui.Scaleform.channels',
              'messenger.gui.Scaleform.channels.layout',
              'messenger.gui.Scaleform.channels.bw_chat2',
              'messenger.gui.Scaleform.channels.bw_chat2.battle_controllers'):
    _module(_name)


class FILL_COLORS(object):
    BLACK = 1
    BROWN = 2


sys.modules['messenger.gui.Scaleform'].FILL_COLORS = FILL_COLORS


class View(object):
    def __init__(self):
        self.lines = []

    def addMessage(self, text, fillColor=0, avatarSessionID=''):
        self.lines.append(text)


class BattleLayout(object):
    """Mirrors messenger/gui/Scaleform/channels/layout.py (1.46)."""

    def __init__(self):
        self._view = View()
        self._channel = object()
        self.sent = []
        self.cooldown_calls = 0

    def canSendMessage(self):
        if self.cooldown_calls > 0:
            self.cooldown_calls -= 1
            return (False, 'cooldown')
        return (True, '')

    def isEnabled(self):
        return True

    def sendMessage(self, message):
        result, errorMsg = self.canSendMessage()
        if result:
            self._broadcast(message)
        elif self._view is not None:
            self._view.addMessage('ERR ' + errorMsg)
        return result

    def addMessage(self, message, doFormatting=True):
        return True

    def _broadcast(self, message):
        raise NotImplementedError


BattleLayout.__module__ = 'messenger.gui.Scaleform.channels.layout'
sys.modules['messenger.gui.Scaleform.channels.layout'].BattleLayout = BattleLayout


class TeamChannelController(BattleLayout):
    def _broadcast(self, message):
        self.sent.append(message)


TeamChannelController.__module__ = \
    'messenger.gui.Scaleform.channels.bw_chat2.battle_controllers'


class Messenger(object):
    """Mirrors BattleMessengerView.sendMessageToChannel: returns True to Flash
    (input box cleared) regardless of the controller's return value."""

    def __init__(self, controller):
        self.controller = controller
        self.input_box = u''

    def type(self, text):
        self.input_box = text

    def enter(self):
        raw = self.input_box
        self.controller.sendMessage(raw)
        self.input_box = u''
        return True


# ---------------------------------------------------------------- load mod
WORKDIR = tempfile.mkdtemp(prefix='tct_')
os.chdir(WORKDIR)
mod = (imp.load_compiled if SRC.endswith('.pyc') else imp.load_source)(
    'mod_TonymocchiChatTranslator', SRC)
mod.init()

RU = {
    u'안녕하세요': u'Здравствуйте',
    u'좌측 지원 부탁해요': u'Помогите на левом фланге',
    u'hello': u'привет',
    u'느린 문장': u'медленная фраза',
    u'빠른 문장': u'быстрая фраза',
}
gate = threading.Event()
gate.set()
calls = []


def fake_google(text):
    calls.append(text)
    if text == u'느린 문장':
        gate.wait(5)
    if text == u'실패':
        raise IOError('offline')
    return RU.get(text, u'перевод:' + text)


def fail(text):
    raise IOError('offline')


mod._OUT_PROVIDERS.update({'google': fake_google, 'google_alt': fail,
                           'lingva': fail, 'mymemory': fail})


def pump_until(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        mod._pump()
        if cond():
            return True
        time.sleep(0.01)
    mod._pump()
    return cond()


def fresh(keep_cache=False):
    if not keep_cache:
        mod._cache.clear()
    ctrl = TeamChannelController()
    return ctrl, Messenger(ctrl)


FAILED = []


def check(name, ok):
    print('%-58s %s' % (name, 'ok' if ok else 'FAIL'))
    if not ok:
        FAILED.append(name)


# ---------------------------------------------------------------- tests
check('send hook installed on BattleLayout.sendMessage',
      getattr(BattleLayout.sendMessage, mod._SEND_MARK, False))
check('incoming addMessage hook still installed',
      getattr(BattleLayout.addMessage, '_TonymocchiChatTranslator_hooked', False))

ctrl, chat = fresh()
chat.type(u'hello there')
chat.enter()
check('plain line is broadcast immediately and unchanged',
      ctrl.sent == [u'hello there'])

ctrl, chat = fresh()
chat.type(u'/t 안녕하세요')
chat.enter()
check('/t line is NOT broadcast before translation', ctrl.sent == [])
check('input box cleared right after Enter', chat.input_box == u'')
check('/t line is broadcast in Russian',
      pump_until(lambda: ctrl.sent == [u'Здравствуйте']))

# Requirement 4: what happens after Enter must not influence the sent text.
ctrl, chat = fresh()
gate.clear()
chat.type(u'/t 느린 문장')
chat.enter()
for key in u'wwwasd':                 # driving keys typed while waiting
    chat.type(chat.input_box + key)
chat.type(u'')
chat.type(u'gg')                       # an unrelated plain line
chat.enter()
check('plain line typed after /t is not held back', ctrl.sent == [u'gg'])
gate.set()
check('/t uses only the Enter-time snapshot',
      pump_until(lambda: ctrl.sent == [u'gg', u'медленная фраза']))

ctrl, chat = fresh()
gate.clear()
chat.type(u'/t 느린 문장')
chat.enter()
chat.type(u'/t 빠른 문장')
chat.enter()
gate.set()
check('two /t lines keep their order',
      pump_until(lambda: ctrl.sent == [u'медленная фраза', u'быстрая фраза']))

ctrl, chat = fresh()
for line in (u'/T hello', u'/е hello', u'/ㅅ hello', u'  /t   hello  '):
    chat.type(line)
    chat.enter()
check('/T, /е, /ㅅ and surrounding spaces are accepted',
      pump_until(lambda: ctrl.sent == [u'привет'] * 4))

ctrl, chat = fresh()
for line in (u'/test', u'/tank', u't 안녕', u'/x 안녕'):
    chat.type(line)
    chat.enter()
check('/test, /tank, "t ...", "/x ..." are passed through',
      ctrl.sent == [u'/test', u'/tank', u't 안녕', u'/x 안녕'])

ctrl, chat = fresh()
chat.type(u'/t')
chat.enter()
chat.type(u'/t    ')
chat.enter()
mod._pump()
check('bare /t sends nothing and shows a local hint',
      ctrl.sent == [] and len(ctrl._view.lines) == 2)

ctrl, chat = fresh()
chat.type(u'/t 실패')
chat.enter()
check('failed translation: nothing sent, local notice shown',
      pump_until(lambda: len(ctrl._view.lines) == 1) and ctrl.sent == []
      and u'실패' in ctrl._view.lines[0])

ctrl, chat = fresh()
ctrl.cooldown_calls = 3
chat.type(u'/t 좌측 지원 부탁해요')
chat.enter()
check('broadcast cooldown is retried, then sent once',
      pump_until(lambda: ctrl.sent == [u'Помогите на левом фланге'])
      and not [l for l in ctrl._view.lines if l.startswith('ERR')])

ctrl, chat = fresh()
chat.type(u'/t 안녕하세요')
chat.enter()
pump_until(lambda: ctrl.sent)
ctrl, chat = fresh(keep_cache=True)
del calls[:]
chat.type(u'/t 안녕하세요')
chat.enter()
check('cached translation is sent synchronously without a request',
      ctrl.sent == [u'Здравствуйте'] and calls == [])

ctrl, chat = fresh()
chat.type(u'/t hello'.encode('utf-8'))
chat.enter()
check('byte-string input is answered with a UTF-8 byte string',
      pump_until(lambda: ctrl.sent == [u'привет'.encode('utf-8')]))

ctrl, chat = fresh()
gate.clear()
chat.type(u'/t 느린 문장')
chat.enter()
ctrl._channel = None                   # battle ended, controller cleared
gate.set()
pump_until(lambda: not mod._outbox)
check('job for a cleared controller is dropped quietly',
      ctrl.sent == [] and not mod._outbox)

ctrl, chat = fresh()
mod.g_config.data['outgoingEnabled'] = False
chat.type(u'/t 안녕하세요')
chat.enter()
mod.g_config.data['outgoingEnabled'] = True
check('setting off: /t line is sent untouched', ctrl.sent == [u'/t 안녕하세요'])

check('entity unescape (MyMemory style)',
      mod._unescape_entities(u'&quot;да&quot; &#39;x&#39; &amp;') == u'"да" \'x\' &')
check('source guess', [mod._guess_source_lang(t) for t in
                       (u'안녕', u'hello', u'привет', u'こんにちは')]
      == ['ko', 'en', 'ru', 'ja'])


# External override regression checks (both UI editions).
if not os.path.isdir(mod._LOG_DIR):
    os.makedirs(mod._LOG_DIR)
def write_override(name, contents):
    with open(os.path.join(mod._LOG_DIR, name), 'wb') as handle:
        handle.write(contents.encode('utf-8'))
    mod._OVERRIDE_STATE.clear()

write_override('overrides.txt', u'# comment\nпривет = 안녕하세요\n')
write_override('overrides_en.txt', u'привет = Hello\n')
check('external KO override', mod.external_override_lookup(u'привет', 'ko') == u'안녕하세요')
check('external EN override', mod.external_override_lookup(u'привет', 'en') == u'Hello')
check('outgoing RU unaffected', mod.external_override_lookup(u'привет', 'ru') is None)
check('exact matching', mod.external_override_lookup(u'привет друг', 'ko') is None)
write_override('overrides.txt', u'привет = 반갑습니다\n')
check('updated override', mod.external_override_lookup(u'привет', 'ko') == u'반갑습니다')

os.chdir(HERE)
shutil.rmtree(WORKDIR, ignore_errors=True)
print('\n%d failed' % len(FAILED))
sys.exit(1 if FAILED else 0)
