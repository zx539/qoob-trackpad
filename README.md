# QOOB 触控板在 Fedora 上的多点触控

这款 QOOB 的 2.4 GHz 接收器以 `05ac:0265` 枚举。Fedora 45 默认用 `magicmouse` 接管两个接口，其中一个接口实际提供标准多点触控报告。将它交给内核自带的 `hid-multitouch` 后，GNOME 可以收到独立触点。实机检测到三个同时触点。

适用于与实测设备的 USB HID 分组、设备 ID 和报告描述符 SHA-256 均一致的接口。其他固件可能无法匹配。蓝牙模式只暴露鼠标和键盘，脚本只处理 USB 接收器。

## 先做一次临时测试

在 Fedora 终端连接 2.4 GHz 接收器，切换到对应无线通道。脚本使用 Python 3 标准库。测试时保留内置触控板或备用鼠标。

```bash
git clone https://github.com/zx539/qoob-trackpad.git
cd qoob-trackpad
python3 -I qoob-test.py --check
sudo python3 -I qoob-test.py
```

看到提示后，在 20 秒内先用两指再用三指滑动。脚本只统计触点和坐标轴事件。若从原驱动切换后未检测到至少两个触点，脚本会尝试恢复原绑定。测试成功后可直接试用。未安装自动切换时，拔插接收器即可恢复默认驱动。

## 按需启用自动切换

先检查脚本，再以管理员身份安装。依赖 systemd、udev 和支持 `udevadm verify` 的版本。

```bash
sudo python3 -I qoob-multitouch.py install
python3 -I qoob-multitouch.py status
```

安装器在 `/usr/local/libexec/qoob-multitouch.py` 放置独立副本，在 `/etc/udev/rules.d/91-qoob-multitouch.rules` 和 `/etc/systemd/system/qoob-multitouch@.service` 安装热插拔规则与一次性服务。每次接入先校验报告描述符，再切换匹配的接口。内核模块、其他苹果设备的全局设置和 GNOME 偏好保持原样。

拔插后再次执行 `status`，确认驱动为 `hid-multitouch`。事件编号会变化。若没有切换，可查阅 `journalctl -b -u 'qoob-multitouch@*'`。若需要移除，请使用安装时的相同版本，随后重新插拔。

```bash
sudo python3 -I /usr/local/libexec/qoob-multitouch.py remove
```

## 验证范围

实测环境为 Fedora 45、Linux 7.3.6、GNOME Wayland。三个触点可以同时上报，应用缩放、三指工作区切换等行为仍取决于桌面和应用。请单独验证开机与热插拔。离线测试无需管理员权限或真实接收器。

```bash
python3 -m unittest discover -s tests -v
```
