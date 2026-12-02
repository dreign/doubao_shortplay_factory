# -*- coding: utf-8 -*-
"""服务守护：每 30 秒探一次 8901，连续两次探不通就把 serve.py 重新拉起来。
日志写 日志/guard.log；被计划任务在登录时启动，所以关掉浏览器也不影响。"""
import json, os, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "http://127.0.0.1:8901/api/overview?p=projects/project1"
LOG = os.path.join(ROOT, "projects", "project1", "日志", "guard.log")
PY = sys.executable


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write("[%s] %s\n" % (time.strftime("%m-%d %H:%M:%S"), msg))


def alive():
    try:
        with urllib.request.urlopen(URL, timeout=4) as r:
            return r.status == 200
    except Exception:
        return False


def start():
    d = os.path.join(ROOT, "projects", "project1", "日志")
    os.makedirs(d, exist_ok=True)
    out = open(os.path.join(d, "server.out"), "a", encoding="utf-8")
    sub = subprocess.Popen([PY, "serve.py"], cwd=ROOT, stdout=out, stderr=sub,
                           creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    log("拉起 serve.py pid=%s" % sub.pid)


if __name__ == "__main__":
    import socket
    lock = socket.socket()  # 单实例锁：占住 8912，抢不到就说明已有一个守护在跑
    try:
        lock.bind(("127.0.0.1", 8912))
        lock.listen(1)
    except Exception:
        sys.exit(0)
    miss = 0
    log("守护启动 pid=%s" % os.getpid())
    while True:
        if alive():
            if miss:
                log("服务恢复")
            miss = 0
        else:
            miss += 1
            log("探测失败 x%d" % miss)
            if miss >= 2:
                start()
                miss = 0
        time.sleep(30)
