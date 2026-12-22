#!/usr/bin/python3 -I
"""Install, inspect or remove the QOOB 2.4 GHz multitouch driver selection."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

HID = Path('/sys/bus/hid')
MODALIAS = 'hid:b0003g0004v000005ACp00000265'
DIGEST = '3538ba1f8f5598e8fb0fbb3a65aa92199cbfc747b97abfd165bcc618215a55a0'
OLD, NEW = 'magicmouse', 'hid-multitouch'
HELPER = Path('/usr/local/libexec/qoob-multitouch.py')
UNIT = Path('/etc/systemd/system/qoob-multitouch@.service')
RULE = Path('/etc/udev/rules.d/91-qoob-multitouch.rules')
RULE_TEXT = '''# QOOB 2.4 GHz precision touchpad
ACTION=="add", SUBSYSTEM=="hid", KERNEL=="0003:05AC:0265.*", ENV{MODALIAS}=="hid:b0003g0004v000005ACp00000265", TAG+="systemd", ENV{SYSTEMD_WANTS}+="qoob-multitouch@%k.service"
'''
UNIT_TEXT = '''[Unit]
Description=Select multitouch driver for QOOB receiver %i
After=systemd-modules-load.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /usr/local/libexec/qoob-multitouch.py bind %i
TimeoutStartSec=20
'''

def matches(p):
    if not re.fullmatch(r'0003:05AC:0265\.[0-9a-fA-F]+', p.name):
        return False
    try:
        return ((p / 'modalias').read_text().strip() == MODALIAS and
                hashlib.sha256((p / 'report_descriptor').read_bytes()).hexdigest() == DIGEST)
    except FileNotFoundError:
        return False

def driver(p):
    return (p / 'driver').resolve().name if (p / 'driver').is_symlink() else None

def touch(p):
    for node in p.glob('input/input*/event*'):
        axes = int(''.join((node.parent / 'capabilities/abs').read_text().split()), 16)
        if all(axes & (1 << axis) for axis in (47, 53, 54, 57)):
            return node.name
    return None

def write(p, name, action):
    (HID / 'drivers' / name / action).write_text(p.name, encoding='ascii')

def activate(p):
    for _ in range(50):
        if not p.exists():
            return
        if driver(p) and (p / 'report_descriptor').exists():
            break
        time.sleep(.1)
    if not matches(p):
        return
    current = driver(p)
    if current == NEW:
        if not touch(p):
            raise RuntimeError('未发现多点输入节点，请拔插接收器重试。')
        print(p.name, NEW, touch(p))
        return
    if current != OLD:
        raise RuntimeError('驱动状态与实测时不同，停止切换。')
    if not (HID / 'drivers' / NEW / 'bind').exists():
        subprocess.run(['/usr/sbin/modprobe', 'hid_multitouch'], check=True)
    try:
        write(p, OLD, 'unbind')
        write(p, NEW, 'bind')
        for _ in range(30):
            if driver(p) == NEW and touch(p):
                print(p.name, NEW, touch(p))
                return
            time.sleep(.1)
        raise RuntimeError('未生成多点触控节点。')
    except BaseException:
        if p.exists() and driver(p) == NEW:
            write(p, NEW, 'unbind')
        if p.exists() and driver(p) is None:
            write(p, OLD, 'bind')
        raise

def contents():
    return {HELPER: Path(__file__).read_bytes(), UNIT: UNIT_TEXT.encode(), RULE: RULE_TEXT.encode()}

def reload_config():
    subprocess.run(['/usr/bin/systemctl', 'daemon-reload'], check=True)
    subprocess.run(['/usr/bin/udevadm', 'control', '--reload-rules'], check=True)

def configure(install):
    files = contents()
    for path, data in files.items():
        if path.is_symlink() or (path.exists() and path.read_bytes() != data):
            raise RuntimeError(f'文件内容有变化，已保留 {path}')
    if not install:
        for path in reversed(files):
            path.unlink(missing_ok=True)
        reload_config()
        print('自动切换已卸载。拔插接收器即可恢复默认驱动。')
        return
    created = []
    try:
        for path, data in files.items():
            path.parent.mkdir(mode=0o755, exist_ok=True)
            if not path.exists():
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                    temp = Path(tmp.name)
                    try:
                        tmp.write(data)
                        tmp.flush()
                        os.fchmod(tmp.fileno(), 0o644)
                        os.link(temp, path)
                        created.append(path)
                    finally:
                        temp.unlink(missing_ok=True)
            if path.stat().st_uid or path.stat().st_mode & 0o022:
                raise RuntimeError(f'请检查文件权限 {path}')
        if Path('/usr/sbin/restorecon').exists():
            subprocess.run(['/usr/sbin/restorecon', *files], check=True)
        subprocess.run(['/usr/bin/udevadm', 'verify', RULE], check=True)
        reload_config()
    except BaseException:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        if created:
            reload_config()
        raise
    print('已安装 QOOB 自动切换规则。')
    for p in (HID / 'devices').glob('0003:05AC:0265.*'):
        if matches(p):
            activate(p)

def main(args):
    if args in ([], ['status']):
        print('自动切换配置', '已安装' if all(x.is_file() for x in (HELPER, UNIT, RULE)) else '未安装')
        devices = [p for p in (HID / 'devices').glob('0003:05AC:0265.*') if matches(p)]
        if not devices:
            print('未发现匹配的 QOOB 2.4G 接收器。')
        for p in devices:
            print(p.name, driver(p), touch(p) or '无多点输入节点')
        return
    if os.geteuid():
        raise RuntimeError('安装和卸载需要 sudo。')
    if args in (['install'], ['remove']):
        configure(args == ['install'])
    elif len(args) == 2 and args[0] == 'bind' and re.fullmatch(r'0003:05AC:0265\.[0-9a-fA-F]+', args[1]):
        activate(HID / 'devices' / args[1])
    else:
        raise RuntimeError('请使用 install、status 或 remove。')

if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
