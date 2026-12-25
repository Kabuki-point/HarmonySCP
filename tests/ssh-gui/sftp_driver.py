"""Visible-node GUI actions. Dumps stay in memory, including Picker windows."""
import time
import re
import ui_driver as ui


def find(text, kind=None, timeout=20):
    choices = text if isinstance(text, tuple) else (text,)
    deadline = time.monotonic() + timeout
    for turn in range(100):
        nodes = ui.layout()
        matches = [n for n in nodes if (n.get('text') in choices or n.get('hint') in choices or n.get('originalText') in choices)
                   and (kind is None or n.get('type') == kind) and n.get('visible') != 'false']
        if matches:
            return matches[0]
        if time.monotonic() >= deadline:
            raise AssertionError('GUI node not found: ' + str(text))
        ui.swipe(turn % 8 >= 5)
    raise AssertionError('GUI search exhausted')


def click(text, kind=None):
    node = find(text, kind)
    if node.get('enabled') == 'false':
        raise AssertionError('GUI node disabled: ' + str(text))
    ui.shell('uitest', 'uiInput', 'click', *ui.center(node))
    time.sleep(.3)


def input_text(hint, value):
    node = find(hint, 'TextInput')
    ui.shell('uitest', 'uiInput', 'click', *ui.center(node))
    ui.shell('uitest', 'uiInput', 'keyEvent', 2072, 2017)
    ui.shell('uitest', 'uiInput', 'keyEvent', 2055)
    ui.shell('uitest', 'uiInput', 'text', value)
    ui.shell('uitest', 'uiInput', 'keyEvent', 'Back')


def connect(expect_directory=True):
    ui.top()
    ui.fill()
    click('连接服务器', 'Button')
    find('核对服务器身份')
    ui.trust()
    if expect_directory:
        find('/work', 'Text')


def navigate(path):
    # The path input's text changes after every successful navigation.
    for _ in range(6):
        nodes = [n for n in ui.layout() if n.get('type') == 'TextInput' and
                 (n.get('text', '').startswith('/') or n.get('text') == '.' or
                  n.get('hint') == '远端目录路径，或 .')]
        if nodes:
            current = nodes[0].get('text') or '远端目录路径，或 .'
            input_text(current, path)
            click('前往', 'Button')
            return
        ui.swipe(True)
    raise AssertionError('Remote path input missing')


def selected(name):
    click(name, 'Text')


def texts():
    return [n.get('text', '') for n in ui.layout()]


def picker_icon(confirm):
    # System sheet uses unlabeled icon columns; anchor to SheetPage, never absolute screen pixels.
    nodes = ui.layout()
    sheet = next(n for n in nodes if n.get('type') == 'SheetPage')
    left, top, right, bottom = map(int, re.findall(r'-?\d+', sheet['bounds']))
    icons = [n for n in nodes if n.get('type') == 'Column' and n.get('clickable') == 'true'
             and n.get('hierarchy', '').startswith(sheet['hierarchy'] + ',')
             and top <= ui.center(n)[1] <= top + (right - left) * .15]
    icons.sort(key=lambda n: ui.center(n)[0])
    if len(icons) != 3:
        raise AssertionError('Unexpected system Picker icon layout')
    ui.shell('uitest', 'uiInput', 'click', *ui.center(icons[-1] if confirm else icons[0]))
    time.sleep(.4)
