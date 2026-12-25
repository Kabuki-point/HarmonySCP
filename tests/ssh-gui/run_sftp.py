"""Repeatable local SFTP GUI cases with independent server file assertions."""
import argparse
import hashlib
import json
import time
import shlex
from pathlib import Path
from config import BUNDLE, DATA
import ui_driver as ui
import sftp_driver as gui

ROOT = DATA / 'sftp-root'
RESULTS = DATA / 'sftp-results.json'


def wait_file(predicate, description, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.1)
    raise AssertionError(description)


def cache_directories():
    output = ui.shell('ls', '/data/app/el2/100/base/com.example.har_scp/haps/entry/cache')
    return {name.strip() for name in output.splitlines() if name.strip().startswith('sftp-')}


def check_cache(baseline):
    wait_file(lambda: cache_directories() == baseline, 'New download cache directory was not cleaned', 15)


def management():
    gui.find('中文 空格.bin')
    gui.click('刷新', 'Button')
    gui.find('中文 空格.bin')
    gui.click('新建文件夹', 'Button')
    gui.input_text('输入名称', 'gui-folder')
    gui.click('取消', 'Button')
    assert not (ROOT / 'work/gui-folder').exists()
    gui.click('新建文件夹', 'Button')
    gui.input_text('输入名称', 'gui-folder')
    gui.click('确认', 'Button')
    wait_file(lambda: (ROOT / 'work/gui-folder').is_dir(), 'mkdir not reflected on server')
    gui.selected('gui-folder')
    gui.click('打开文件夹', 'Button')
    gui.find('/work/gui-folder', 'Text')
    gui.click('上一级', 'Button')
    gui.find('/work', 'Text')
    gui.selected('gui-folder')
    gui.click('重命名', 'Button')
    gui.input_text('gui-folder', 'gui-renamed')
    gui.click('确认', 'Button')
    wait_file(lambda: (ROOT / 'work/gui-renamed').is_dir(), 'rename not reflected on server')
    gui.selected('gui-renamed')
    gui.click('删除', 'Button')
    gui.click('取消', 'Button')
    assert (ROOT / 'work/gui-renamed').is_dir()
    gui.click('删除', 'Button')
    gui.click('确认删除', 'Button')
    wait_file(lambda: not (ROOT / 'work/gui-renamed').exists(), 'rmdir not reflected on server')
    gui.navigate('/')
    gui.find('/', 'Text')
    gui.navigate('/work')
    gui.find('/work', 'Text')


def download():
    gui.selected('中文 空格.bin')
    gui.click('下载文件', 'Button')
    gui.find('保存下载文件', 'Button')


def cancel_download():
    baseline = cache_directories()
    gui.navigate('/')
    gui.find('large.bin')
    gui.selected('large.bin')
    gui.click('下载文件', 'Button')
    gui.find('取消传输', 'Button')
    busy_restrictions()
    gui.click('取消传输', 'Button')
    gui.find('传输已取消')
    check_cache(baseline)
    gui.navigate('/work')
    gui.find('/work', 'Text')
    download()
    gui.click('丢弃下载', 'Button')
    gui.find('已丢弃下载文件')
    check_cache(baseline)


def failures():
    source = ROOT / 'work' / '中文 空格.bin'
    baseline = source.read_bytes()
    (ROOT / 'work' / 'sentinel.bin').write_bytes(b'sentinel')
    gui.click('刷新', 'Button')
    gui.selected('中文 空格.bin')
    gui.click('重命名', 'Button')
    gui.input_text('中文 空格.bin', 'sentinel.bin')
    gui.click('确认', 'Button')
    gui.find('重命名失败，请检查同名项目和写权限')
    assert source.read_bytes() == baseline
    assert (ROOT / 'work/sentinel.bin').read_bytes() == b'sentinel'
    gui.selected('sentinel.bin')
    gui.click('重命名', 'Button')
    gui.input_text('sentinel.bin', 'renamed-file.bin')
    gui.click('取消', 'Button')
    assert (ROOT / 'work/sentinel.bin').read_bytes() == b'sentinel'
    gui.click('重命名', 'Button')
    gui.input_text('sentinel.bin', 'renamed-file.bin')
    gui.click('确认', 'Button')
    wait_file(lambda: (ROOT / 'work/renamed-file.bin').exists(), 'file rename failed')
    gui.selected('renamed-file.bin')
    gui.click('删除', 'Button')
    gui.click('确认删除', 'Button')
    wait_file(lambda: not (ROOT / 'work/renamed-file.bin').exists(), 'file deletion failed')
    (ROOT / 'work/nonempty').mkdir(exist_ok=True)
    (ROOT / 'work/nonempty/keep').write_bytes(b'keep')
    gui.click('刷新', 'Button')
    gui.selected('nonempty')
    gui.click('删除', 'Button')
    gui.click('确认删除', 'Button')
    gui.find('无法删除文件夹，请确认文件夹为空且有写权限')
    assert (ROOT / 'work/nonempty/keep').read_bytes() == b'keep'
    (ROOT / 'work/nonempty/keep').unlink()
    (ROOT / 'work/nonempty').rmdir()
    gui.navigate('/missing')
    gui.find('远端文件或目录不存在，请检查路径')
    gui.navigate('/denied')
    gui.find('远端拒绝访问，请检查文件或目录权限')
    gui.navigate('/work')
    gui.find('/work', 'Text')


def interrupted():
    baseline = cache_directories()
    gui.navigate('/')
    gui.selected('large.bin')
    gui.click('下载文件', 'Button')
    gui.find('取消传输', 'Button')
    (DATA / 'mode').write_text('drop')
    # The server disconnects an active transfer, never a system SSH daemon.
    gui.find('连接失败', timeout=40)
    check_cache(baseline)
    (DATA / 'mode').write_text('normal')
    gui.connect()
    download()
    gui.click('丢弃下载', 'Button')


def background():
    baseline = cache_directories()
    gui.navigate('/')
    gui.selected('large.bin')
    gui.click('下载文件', 'Button')
    gui.find('取消传输', 'Button')
    ui.shell('uitest', 'uiInput', 'keyEvent', 'Home')
    ui.shell('aa', 'start', '-a', 'EntryAbility', '-b', BUNDLE)
    gui.find('准备连接')
    check_cache(baseline)
    gui.connect()
    download()
    gui.click('丢弃下载', 'Button')


def save_picker(remote_name="中文 空格.bin", source=None, record_upload=True):
    # Start from the ready-to-save GUI; cancelling must retain the download.
    gui.click('保存下载文件', 'Button')
    gui.find('Download', 'Text')
    gui.picker_icon(False)
    gui.find('保存下载文件', 'Button')
    gui.click('保存下载文件', 'Button')
    gui.find('Download', 'Text')
    name = 'hscp-' + DATA.name + '-' + remote_name
    gui.input_text(remote_name, name)
    gui.click('Download', 'Text')
    gui.picker_icon(True)
    gui.find('文件已保存到设备')
    device_path = '/storage/media/100/local/files/Docs/Download/' + name
    output = ui.shell('sha256sum ' + shlex.quote(device_path))
    expected = hashlib.sha256((source or ROOT / 'work/中文 空格.bin').read_bytes()).hexdigest()
    assert output.split()[0] == expected, 'Picker export SHA256 differs'
    if record_upload:
        (DATA / 'export.json').write_text(json.dumps({'name': name, 'sha256': expected}))


def recovery():
    cancel_download()
    background()
    interrupted()


def choose_upload(name=None):
    gui.click(('重新选择上传文件', '选择上传文件'), 'Button')
    gui.find('浏览', 'Text')
    ui.shell('uitest', 'uiInput', 'keyEvent', 'Back')
    gui.click(('重新选择上传文件', '选择上传文件'), 'Button')
    gui.click('浏览', 'Text')
    gui.click('我的手机', 'Text')
    gui.click('Download', 'Text')
    name = name or json.loads((DATA / 'export.json').read_text())['name']
    gui.click(name, 'Text')
    gui.find('已选择上传文件')
    return name


def upload():
    (ROOT / 'work/gui-upload.bin').unlink(missing_ok=True)
    name = choose_upload()
    gui.input_text(name, 'gui-upload.bin')
    gui.click('上传到当前目录', 'Button')
    target = ROOT / 'work/gui-upload.bin'
    wait_file(target.exists, 'Upload target missing', 40)
    expected = (ROOT / 'work/中文 空格.bin').read_bytes()
    assert target.read_bytes() == expected, 'Uploaded contents differ'
    gui.find('文件已上传')
    target.write_bytes(b'protected-sentinel')
    gui.click('上传到当前目录', 'Button')
    gui.find('无法发布远端文件，目标可能已存在，请检查路径或更换文件名')
    assert target.read_bytes() == b'protected-sentinel', 'Same-name upload changed target'
    assert not list(ROOT.rglob('.harmonyscp-*.part')), 'Upload left temporary files'
    target.unlink()


def cancel_upload():
    (ROOT / 'work/cancel-upload.bin').unlink(missing_ok=True)
    name = choose_upload()
    gui.input_text(name, 'cancel-upload.bin')
    (DATA / 'mode').write_text('slow')
    gui.click('上传到当前目录', 'Button')
    gui.find('取消传输', 'Button')
    # Wait until bytes reached the server, not merely until the button exists.
    wait_file(lambda: any(p.stat().st_size > 0 for p in ROOT.rglob('.harmonyscp-*.part')), 'No upload progress')
    gui.click('取消传输', 'Button')
    gui.find('传输已取消')
    (DATA / 'mode').write_text('normal')
    assert not (ROOT / 'work/cancel-upload.bin').exists()
    wait_file(lambda: not list(ROOT.rglob('.harmonyscp-*.part')), 'Cancelled upload left temporary files')
    gui.click('上传到当前目录', 'Button')
    wait_file(lambda: (ROOT / 'work/cancel-upload.bin').exists(), 'Upload retry failed')
    assert (ROOT / 'work/cancel-upload.bin').read_bytes() == (ROOT / 'work/中文 空格.bin').read_bytes()
    (ROOT / 'work/cancel-upload.bin').unlink()


def empty_large():
    gui.navigate('/')
    for name in ('empty.bin', 'large.bin'):
        gui.selected(name)
        gui.click('下载文件', 'Button')
        gui.find('保存下载文件', 'Button', timeout=120)
        save_picker(name, ROOT / name, False)
        exported_name = 'hscp-' + DATA.name + '-' + name
        choose_upload(exported_name)
        destination = 'returned-' + name
        gui.input_text(exported_name, destination)
        gui.click('上传到当前目录', 'Button')
        wait_file(lambda: (ROOT / destination).exists(), 'Empty/large upload missing', 120)
        assert hashlib.sha256((ROOT / destination).read_bytes()).digest() == hashlib.sha256((ROOT / name).read_bytes()).digest()
        gui.find('文件已上传', timeout=30)
        (ROOT / destination).unlink()



def upload_fault(background_mode=False):
    name = choose_upload()
    destination = 'background-upload.bin' if background_mode else 'interrupted-upload.bin'
    (ROOT / 'work' / destination).unlink(missing_ok=True)
    gui.input_text(name, destination)
    (DATA / 'mode').write_text('slow')
    gui.click('上传到当前目录', 'Button')
    gui.find('取消传输', 'Button')
    wait_file(lambda: any(p.stat().st_size > 0 for p in ROOT.rglob('.harmonyscp-*.part')), 'No upload progress')
    if background_mode:
        ui.shell('uitest', 'uiInput', 'keyEvent', 'Home')
        ui.shell('aa', 'start', '-a', 'EntryAbility', '-b', BUNDLE)
        gui.find('准备连接')
    else:
        (DATA / 'mode').write_text('drop')
        gui.find('连接失败', timeout=40)
    assert not (ROOT / 'work' / destination).exists(), 'Interrupted upload published a final target'
    leftovers = list(ROOT.rglob('.harmonyscp-*.part'))
    (DATA / 'mode').write_text('normal')
    gui.connect()
    after_reconnect = list(ROOT.rglob('.harmonyscp-*.part'))
    assert not (ROOT / 'work' / destination).exists(), 'Reconnect published an interrupted upload'
    # Retry the same destination after reconnect, using the retained Picker selection.
    gui.click('上传到当前目录', 'Button')
    wait_file(lambda: (ROOT / 'work' / destination).exists(), 'Reconnect upload retry failed', 40)
    assert (ROOT / 'work' / destination).read_bytes() == (ROOT / 'work/中文 空格.bin').read_bytes()
    (DATA / (destination + '.json')).write_text(json.dumps({
        'partial_files_after_disconnect': len(leftovers),
        'partial_files_after_reconnect': len(after_reconnect),
        'retry': 'PASS',
    }))
    # Server-side cleanup belongs to this fixture only; it is not evidence of app cleanup.
    for partial in leftovers:
        partial.unlink(missing_ok=True)
    (ROOT / 'work' / destination).unlink()
    if background_mode:
        assert not leftovers, 'Background upload left server temporary files'
    assert not after_reconnect, 'Reconnect left server temporary files; upload retry passed'


def no_sftp():
    gui.find('服务器未能启动 SFTP，请检查子系统配置')
    gui.click('断开连接', 'Button')
    gui.find('准备连接')
    (DATA / 'mode').write_text('normal')
    gui.connect()
    gui.find('中文 空格.bin')


def busy_restrictions():
    node = gui.find('前往', 'Button')
    assert node.get('enabled') == 'false', 'Directory navigation enabled during transfer'
    node = gui.find('新建文件夹', 'Button')
    assert node.get('enabled') == 'false', 'Mutation enabled during transfer'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--case', choices=['management', 'download', 'cancel-download', 'failures', 'interrupted', 'background', 'save-picker', 'recovery', 'upload', 'cancel-upload', 'empty-large', 'upload-interrupted', 'upload-background', 'no-sftp'], required=True)
    p.add_argument('--continue-session', action='store_true')
    a = p.parse_args()
    results = json.loads(RESULTS.read_text()) if RESULTS.exists() else []
    started = time.monotonic()
    try:
        if not a.continue_session:
            ui.shell('aa', 'force-stop', BUNDLE)
            ui.shell('aa', 'start', '-a', 'EntryAbility', '-b', BUNDLE)
            (DATA / 'mode').write_text('no-sftp' if a.case == 'no-sftp' else 'normal')
            gui.connect(a.case != 'no-sftp')
        if a.case == 'save-picker':
            download()
        {'management': management, 'download': download, 'cancel-download': cancel_download, 'failures': failures, 'interrupted': interrupted, 'background': background, 'save-picker': save_picker, 'recovery': recovery, 'upload': upload, 'cancel-upload': cancel_upload, 'empty-large': empty_large, 'upload-interrupted': upload_fault, 'upload-background': lambda: upload_fault(True), 'no-sftp': no_sftp}[a.case]()
        result = 'PASS'
    except Exception as error:
        result = 'FAIL'
        # Only own assertions have non-sensitive details. Never retain HDC raw output.
        print(type(error).__name__ + ': ' + str(error) if isinstance(error, AssertionError) else type(error).__name__)
    finally:
        results.append({'case': a.case, 'result': result, 'seconds': round(time.monotonic() - started, 2)})
        RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(a.case + ': ' + result, flush=True)
    if result != 'PASS':
        raise SystemExit(1)


if __name__ == '__main__':
    main()
