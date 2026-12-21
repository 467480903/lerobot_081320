#!/usr/bin/env python3
"""查机器反复重启的原因: pstore/看门狗/内核panic"""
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


print("===== pstore (上次崩溃现场) =====")
print(run("ls -la /sys/fs/pstore/ 2>/dev/null; head -50 /sys/fs/pstore/console-ramoops* 2>/dev/null"))

print("\n===== 内核重启原因 =====")
print(run("dmesg | grep -iE 'reboot|restart|reset|watchdog|wdt|panic' | head -15"))

print("\n===== 上个boot的最后日志(崩溃前) =====")
print(run("journalctl -b -1 --no-pager | tail -20"))

print("\n===== chrony 时钟同步状态 =====")
print(run("chronyc tracking 2>/dev/null | head -8"))

print("\n===== 看门狗服务 =====")
print(run("systemctl list-units | grep -iE 'watchdog|wdt'; ls /dev/watchdog* 2>/dev/null"))

client.close()
