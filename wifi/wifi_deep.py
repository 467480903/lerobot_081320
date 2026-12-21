#!/usr/bin/env python3
"""深入检查 wlan0 扫描失败与 pad 设备的关联"""
import paramiko

HOST, USER, PASSWORD = "10.42.1.101", "agi", "1"

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect(HOST, username=USER, password=PASSWORD, timeout=15)


def run(cmd, timeout=30):
    full = f"sudo -S -p '' bash -c {cmd!r}"
    stdin, stdout, stderr = client.exec_command(full, timeout=timeout)
    stdin.write(PASSWORD + "\n")
    stdin.flush()
    return stdout.read().decode(errors="replace").strip()


print("===== 开机后 wlan 驱动完整日志（前40条）=====")
print(run("dmesg | grep -E '\\[wlan\\]|wlan:' | head -40"))

print("\n===== pad 是什么设备 =====")
print(run("ip -d addr show pad 2>&1 | head -8; ls /sys/class/net/pad/device 2>/dev/null | head -5"))

print("\n===== wlan0 为什么 down =====")
print(run("dmesg | grep -iE 'wlan0' | head -20"))

print("\n===== 驱动 ini/模块参数 =====")
print(run("cat /etc/modprobe.d/wlan.conf 2>/dev/null; ls /vendor/etc/wifi/ /data/wifi/ 2>/dev/null; cat /lib/firmware/wlan/qca6390/WLAN.INI 2>/dev/null | grep -iE 'gEnableConcurrentSTA|gAPAutoshut|wlanap' | head -10"))

print("\n===== 高负载进程（load 21）=====")
print(run("ps aux --sort=-%cpu | head -8"))

print("\n===== rfkill =====")
print(run("rfkill list"))

client.close()
