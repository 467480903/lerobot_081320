#!/usr/bin/env python3
"""G2 机器人 (10.42.1.101) WiFi 故障诊断脚本

用法: python3 wifi_diag.py [host] [user] [password]
"""
import sys
import time

import paramiko

HOST = sys.argv[1] if len(sys.argv) > 1 else "10.42.1.101"
USER = sys.argv[2] if len(sys.argv) > 2 else "agi"
PASSWORD = sys.argv[3] if len(sys.argv) > 3 else "1"


def connect():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(HOST, username=USER, password=PASSWORD, timeout=15)
    return client


def run(client, cmd, timeout=30, sudo=False):
    if sudo:
        cmd = f"sudo -S -p '' bash -c {cmd!r}"
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    if sudo:
        stdin.write(PASSWORD + "\n")
        stdin.flush()
    out = stdout.read().decode(errors="replace").strip()
    err = stderr.read().decode(errors="replace").strip()
    return out if out.strip() else err


def main():
    client = connect()
    try:
        checks = [
            ("主机/运行时间", "hostname; uptime", False),
            ("nmcli 设备状态", "nmcli device status", False),
            ("接口 IP 状态", "ip -br addr | grep -E 'wlan|wl'", False),
            ("wlan0 连接状态", "iw dev wlan0 link 2>&1; iw dev wlan0 info 2>&1 | grep -E 'type|txpower'", False),
            ("wlan0 txpower", "iw dev wlan0 info 2>&1 | grep txpower", False),
            ("AP (wlanap0) 客户端", "iw dev wlanap0 station dump 2>&1 | grep -cE '^Station'; iw dev wlanap0 station dump 2>&1 | grep signal | head -3", False),
            ("扫描测试 (sudo)", "nmcli dev wifi rescan 2>/dev/null; sleep 6; nmcli dev wifi list 2>&1 | head -10", True),
            ("驱动固件崩溃检查", "dmesg | grep -iE 'firmware.*crash|ssr|recovery|wlan.*down|FW.*restart' | tail -10", True),
            ("NetworkManager 失败记录", "journalctl -u NetworkManager --no-pager --since '2 hours ago' 2>/dev/null | grep -E 'Activation: failed|ssid-not-found' | tail -10", True),
            ("wlan 服务状态", "systemctl is-active rhino_wlan rhino_ap_switch rhino_wifi_channel_monitor 2>&1; pgrep -a hostapd | head -2", False),
        ]
        for title, cmd, sudo in checks:
            print(f"\n{'='*15} {title} {'='*15}")
            print(run(client, cmd, sudo=sudo))
    finally:
        client.close()
    print("\n=== 诊断完成 ===")


if __name__ == "__main__":
    main()
