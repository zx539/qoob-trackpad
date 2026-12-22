#!/usr/bin/python3 -I
"""Temporarily use Linux's multitouch driver on the QOOB USB precision interface."""
import hashlib
import os
from pathlib import Path
import selectors
import signal
import struct
import sys
import time

HID = Path('/sys/bus/hid')
SIGNATURE = '3538ba1f8f5598e8fb0fbb3a65aa92199cbfc747b97abfd165bcc618215a55a0'
MT = 'hid-multitouch'
ORIGINAL = 'magicmouse'
EVENT = struct.Struct('@llHHi')

def receiver():
    matches = []
    for p in (HID / 'devices').glob('0003:05AC:0265.*'):
        if (p / 'modalias').read_text().strip() != 'hid:b0003g0004v000005ACp00000265':
            continue
        if hashlib.sha256((p / 'report_descriptor').read_bytes()).hexdigest() == SIGNATURE:
            matches.append(p)
    if len(matches) != 1:
        raise RuntimeError('请只插入一个与本机检测结果匹配的 QOOB 2.4G 接收器。')
    return matches[0]

def driver(p):
    link = p / 'driver'
    return link.resolve().name if link.is_symlink() else None

def change(p, name, action):
    (HID / 'drivers' / name / action).write_text(p.name, encoding='ascii')

def restore(p):
    if not p.exists():
        print('接收器已拔出，重新插入即可恢复默认驱动。')
        return
    if driver(p) == MT:
        change(p, MT, 'unbind')
    if driver(p) is None:
        change(p, ORIGINAL, 'bind')
    if driver(p) != ORIGINAL:
        raise RuntimeError('请拔插接收器恢复原驱动。')
    print('已恢复原驱动。')

def touch_node(p):
    for node in p.glob('input/input*/event*'):
        bits = int(''.join((node.parent / 'capabilities/abs').read_text().split()), 16)
        if all(bits & (1 << axis) for axis in (47, 53, 54, 57)):
            dev = Path('/dev/input') / node.name
            if dev.exists():
                return dev
    return None

def detect(stream, seconds):
    slot = 0
    contacts = set()
    peak = 0
    axes = set()
    deadline = time.monotonic() + seconds
    with selectors.DefaultSelector() as poll:
        poll.register(stream, selectors.EVENT_READ)
        while time.monotonic() < deadline:
            if not poll.select(max(0, deadline - time.monotonic())):
                break
            data = os.read(stream.fileno(), EVENT.size * 64)
            if not data:
                raise RuntimeError('触控板已断开。')
            for _, _, kind, code, value in EVENT.iter_unpack(data):
                if kind == 0 and code == 3:
                    raise RuntimeError('事件丢失，请重新运行。')
                if kind == 3:
                    if code == 47:
                        slot = value
                    elif code == 57:
                        if value < 0:
                            contacts.discard(slot)
                        else:
                            contacts.add(slot)
                    elif code in (53, 54) and contacts:
                        axes.add(code)
                if kind == 0 and code == 0:
                    peak = max(peak, len(contacts))
                    if peak >= 3 and len(axes) == 2:
                        return peak
    return peak if len(axes) == 2 else 0

def main():
    p = receiver()
    old = driver(p)
    print('QOOB', p.name, '当前驱动', old, flush=True)
    if sys.argv[1:] == ['--check']:
        return
    if sys.argv[1:]:
        raise RuntimeError('可用选项为 --check，直接运行可临时测试。')
    if os.geteuid() != 0:
        raise RuntimeError('临时切换驱动需要 sudo。')
    if old not in (ORIGINAL, MT) or not (HID / 'drivers' / MT / 'bind').exists():
        raise RuntimeError('驱动状态与预期不符，已停止。')
    keep = False
    try:
        if old == ORIGINAL:
            change(p, ORIGINAL, 'unbind')
            change(p, MT, 'bind')
        if driver(p) != MT:
            raise RuntimeError('多点触控驱动绑定失败。')
        for _ in range(40):
            node = touch_node(p)
            if node:
                break
            time.sleep(0.1)
        else:
            raise RuntimeError('没有生成多点触控输入设备。')
        with node.open('rb', buffering=0) as stream:
            print('请在 20 秒内用两指、三指分别在 QOOB 上同时滑动。', flush=True)
            peak = detect(stream, 20)
        print('检测到的最大同时触点数为', peak)
        if peak < 2:
            raise RuntimeError('未验证到双指坐标。请确认设备已切到 2.4G 模式。')
        keep = True
        print('多点输入有效。请试轻点、双指滚动和三指切换工作区。拔插接收器可恢复默认驱动。')
    finally:
        if old == ORIGINAL and not keep:
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(sig, signal.SIG_IGN)
            restore(p)

def interrupt(*_):
    raise KeyboardInterrupt

if __name__ == '__main__':
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, interrupt)
    try:
        main()
    except (RuntimeError, OSError, KeyboardInterrupt) as exc:
        sys.exit('测试停止。' + (str(exc) or '已取消。') + ' 如需恢复，请拔插接收器。')
