"""豆包短剧工厂 · 任务执行器
被 serve.py 或命令行调用；所有产物落进 projects/<项目>/产出 下，不污染 ComfyUI 工作目录。

用法:
  python worker.py <项目> preview E01              # 整集预览
  python worker.py <项目> preview E01 S02          # 单镜预览
  python worker.py <项目> final E01
  python worker.py <项目> vo E01                   # 配音 + 拼正式成片
  python worker.py <项目> qc E01
"""
import asyncio, contextlib, glob, hashlib, json, math, os, re, shutil, statistics, subprocess, sys, tempfile, time, urllib.request, uuid, wave
import array

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assets as A   # 资产索引：人物/场景/道具分造型、分剧集区间
import refcheck as R  # 群演卡 + refs 解析校验（lint 前移）
CFG = json.load(open(os.path.join(HERE, "recipes.json"), encoding="utf-8"))
PROJ_ROOT = os.path.join(HERE, "projects")
FC = CFG["comfy"]
INP = CFG["comfy_input"]
OUT = CFG["comfy_output"]
FF = CFG["ffmpeg"]
BODY = {"preview": 0.45, "final": 0.45}  # 两档都按 9:16 竖屏，仅分辨率不同
SPEAKERS = CFG.get("speakers") or {}      # 角色 -> {id, desc, delivery}，H3 台词用
NATIVE_AUDIO = (CFG.get("audio") or "tts") == "native"  # 原生音轨模式：不做 TTS
TIER_DIR = {"preview": "预览", "final": "正式", "hero": "精修", "multi": "多角色", "link": "衔接"}   # 档位 -> 产出目录


# ---------- 基础 ----------
CNW = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # 子进程不开控制台窗口（否则 detached worker 每跑一次 ffmpeg 就闪一次 cmd）


def _run(args, **kw):
    kw.setdefault("creationflags", CNW)
    return subprocess.run(args, **kw)


# ---------- 响度：两遍 loudnorm，全系统一个口径 ----------
# 单遍 loudnorm 在动态模式下会被真峰值限制拖住，实际到不了目标（实测输入 -8.4 只压到 -11）；
# 而且本文件原来有三套不同目标（句子 -15 / 单镜 -16 / 整集 -17），拼出的片子响度是飘的。
# 现在统一：第一遍量 measured_I/TP/LRA/thresh/offset，第二遍 linear=true 按固定增益推到目标。
LOUD_I, LOUD_TP, LOUD_LRA = -16.0, -1.5, 9.0
LOUD_TOL = 0.7          # 已在目标 ±0.7 LUFS 内就不再重编码


def loud_stats(path):
    """第一遍：量响度实测值；失败或无声返回 {}（调用方退回单遍 loudnorm）。"""
    if not path or not os.path.exists(path):
        return {}
    try:
        r = _run([FF, "-hide_banner", "-nostats", "-i", path, "-af",
                  "loudnorm=I=%s:TP=%s:LRA=%s:print_format=json" % (LOUD_I, LOUD_TP, LOUD_LRA),
                  "-f", "null", "-"], capture_output=True, text=True, errors="ignore", timeout=300)
        t = r.stderr or ""
        i = t.rfind("{")
        if i < 0:
            return {}
        d = json.loads(t[i:t.rfind("}") + 1])
        st = {k: float(d[k]) for k in
              ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")}
        return {} if st["input_i"] < -70 else st      # -inf 的静音镜没有可用增益
    except Exception:
        return {}


def loud_af(st):
    """第二遍滤镜；带实测值时整段固定增益，不做逐帧变化的压缩。"""
    if not st:
        return "loudnorm=I=%s:TP=%s:LRA=%s" % (LOUD_I, LOUD_TP, LOUD_LRA)
    return ("loudnorm=I=%s:TP=%s:LRA=%s:linear=true:measured_I=%s:measured_TP=%s:"
            "measured_LRA=%s:measured_thresh=%s:offset=%s"
            % (LOUD_I, LOUD_TP, LOUD_LRA, st["input_i"], st["input_tp"],
               st["input_lra"], st["input_thresh"], st["target_offset"]))


def loud_ok(st):
    return bool(st) and abs(st["input_i"] - LOUD_I) <= LOUD_TOL and st["input_tp"] <= LOUD_TP + 0.3


def loud_file(src, dst, ar=32000, ac=2):
    """整段音频对齐响度（两遍）；已在容差内只做 anull，不重复压缩。"""
    st = loud_stats(src)
    _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
          "-af", "anull" if loud_ok(st) else loud_af(st),
          "-ar", str(ar), "-ac", str(ac), dst], check=True)
    return dst


def proj_dir(p):
    return os.path.join(PROJ_ROOT, p)


def pfile(p, *rel):
    return os.path.join(proj_dir(p), *rel)


def state_load(p):
    fp = pfile(p, "状态", "state.json")
    if os.path.exists(fp):
        return json.load(open(fp, encoding="utf-8"))
    return {"shots": {}, "eps": {}}


def state_save(p, st):
    os.makedirs(pfile(p, "状态"), exist_ok=True)
    json.dump(st, open(pfile(p, "状态", "state.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def log(p, msg):
    os.makedirs(pfile(p, "日志"), exist_ok=True)
    line = time.strftime("[%m-%d %H:%M:%S] ") + msg
    with open(pfile(p, "日志", "run.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def shots_of(p, ep):
    """读首帧表（含 motion/len）优先，缺失时回落到镜头表。"""
    spec = pfile(p, "镜头", f"首帧表_{ep}.json")
    if os.path.exists(spec):
        d = json.load(open(spec, encoding="utf-8"))
        return [{"name": s["name"], "len": s.get("len", 124), "motion": s.get("motion"),
                 "line": s.get("line", ""), "frame": s.get("frame", ""),
                 "sound": s.get("sound", ""), "music": s.get("music", ""),
                 "refs": s.get("refs", []), "seed": s.get("seed"),
                 "motion_en": s.get("motion_en", ""), "vo": s.get("vo", ""),
                 "handoff": s.get("handoff", ""), "anchors": s.get("anchors", []),
                 "hook": s.get("hook", ""), "looks": s.get("looks", {}),
                 "plan": s.get("plan", ""),
                 "continuity_en": s.get("continuity_en", ""), "_ep": ep} for s in d["shots"]]
    sp = pfile(p, "镜头", f"shots_{ep}.json")
    if not os.path.exists(sp):
        return []
    d = json.load(open(sp, encoding="utf-8"))
    out = []
    for s in d["shots"]:
        txt = s["prompt"]
        out.append({"name": s["name"], "len": 124, "motion": txt, "line": "", "frame": ""})
    return out


def episodes(p):
    return sorted(d for d in os.listdir(pfile(p, "镜头")) if re.fullmatch(r"shots_E\d\d\.json", d))


# ---------- 镜级内容指纹 / 进度 / GPU 互斥 ----------
# 指纹解决"改了提示词片子没变"：原来只看文件在不在，现在要比"这一镜的内容有没有变"。
# 进度解决"跑一半断了不知道跑到哪"：每镜结果落 状态/进度_<EP>.json，重启后照着接着干。
# 互斥解决"两个作业抢一张卡"：CLI 直起和界面起的 worker 都要先拿这同一把锁。
def _stat(fp):
    try:
        st = os.stat(fp)
        return [int(st.st_size), int(st.st_mtime)]
    except Exception:
        return [0, 0]


_SHOTS_CACHE = {}


def shots_of_cached(p, ep):
    """带缓存的镜头表（按 首帧表 + shots_E*.json 的 mtime 失效）。
    指纹多次调用时不必反复读盘；控制台那边传进来的镜头字典也统一从这儿取，
    否则 serve 的 shots_meta 少几个字段，算出来的指纹必然和 worker 对不上。"""
    fp = pfile(p, "镜头", "首帧表_%s.json" % ep)
    sp = pfile(p, "镜头", "shots_%s.json" % ep)
    m = (_stat(fp)[1], _stat(sp)[1])
    c = _SHOTS_CACHE.get((p, ep))
    if c and c[0] == m:
        return c[1]
    ss = shots_of(p, ep)
    _SHOTS_CACHE[(p, ep)] = (m, ss)
    return ss


def shot_fingerprint(p, ep, s, mode):
    """一镜的内容指纹：提示词正文、台词、镜长、首帧与参考图文件状态、时代锁定、配方、种子。
    入参 s 只用来取镜名，正文一律从 shots_of 的规范版本取（防止两个进程口径漂移）。"""
    name = s.get("name") or s.get("shot")
    canon = next((x for x in shots_of_cached(p, ep) if x["name"] == name), None) or s
    first = pfile(p, "镜头", "首帧", "首帧_%s.png" % name)
    refs, lks = [], {}
    for who in (canon.get("refs") or []):
        for sub in ("人物", "场景", "道具"):
            fp = A.resolve_file(p, sub, who, ep, canon)
            if fp:
                refs.append([who, _stat(fp)])
                base = os.path.basename(fp)
                if base != who + ".png" and base != who + "_定妆底图.png":
                    lks[who] = base        # 只有换装/换场景才进指纹，默认造型不动老哈希
                break
            hits = sorted(glob.glob(os.path.join(proj_dir(p), "资产", sub, who + "*.png")))
            if hits:
                refs.append([who, _stat(hits[0])])
                break
    body = {
        "mode": mode, "len": canon["len"], "line": canon.get("line", ""),
        "prompt": (canon.get("h3_prompt_override") or "").strip() or h3_prompt(canon, p), "first": _stat(first), "refs": refs,
        "lock": _stat(pfile(p, "项目设定", "世界锁定.json")),
        "recipe": {k: (CFG["recipes"][mode] or {}).get(k) for k in
                   ("unet", "lora", "steps", "width", "height", "sigmas", "pi_flow", "sampler", "decode")},
        "seed": canon.get("seed") or seed_for(name),
    }
    if lks:
        body["looks"] = lks
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:32]


def stamp_load(p):
    try:
        return json.load(open(pfile(p, "状态", "指纹.json"), encoding="utf-8"))
    except Exception:
        return {}


def stamp_put(p, key, h, extra=None):
    d = stamp_load(p)
    d[key] = dict({"hash": h, "at": time.strftime("%Y-%m-%d %H:%M:%S")}, **(extra or {}))
    fp = pfile(p, "状态", "指纹.json")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    tmp = fp + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, fp)


def shot_ready(p, ep, s, mode, force=False):
    """返回 (能不能跳过, 原因, 当前指纹)。老产物没有指纹时先认下来并补盖，避免升级后全量重跑。"""
    d = TIER_DIR.get(mode, "预览")
    out = pfile(p, "产出", d, ep, s["name"] + ".mp4")
    h = shot_fingerprint(p, ep, s, mode)
    key = "%s:%s" % (mode, s["name"])
    if not os.path.exists(out):
        return False, "缺片", h
    if force:
        return False, "强制重跑", h
    rec = stamp_load(p).get(key)
    if not rec:
        stamp_put(p, key, h, {"backfilled": True})
        return True, "老产物（已补盖指纹）", h
    if rec.get("hash") != h:
        return False, "内容变了 %s→%s" % ((rec.get("hash") or "")[:8], h[:8]), h
    return True, "指纹一致", h


def shot_stale(p, ep, s, mode):
    """只读判断这一镜的产物还算不算"当前内容"：fresh / stale / unknown / missing。
    供 /api/ep 打标用，不补盖指纹（GET 不该改文件）。"""
    d = TIER_DIR.get(mode, "预览")
    out = pfile(p, "产出", d, ep, s["name"] + ".mp4")
    if not os.path.exists(out):
        return "missing", "缺片"
    rec = stamp_load(p).get("%s:%s" % (mode, s["name"]))
    if not rec:
        return "unknown", "还未盖指纹"
    if rec.get("hash") != shot_fingerprint(p, ep, s, mode):
        return "stale", "提示词/台词/参考图/锁定变过"
    return "fresh", ""


def backfill_stamps(p, only_ep=None):
    """把已经出过片、但还没有指纹的老产物一次性盖上（标 backfilled）。
    升级到 P1 那会儿存量项目全是"没指纹"，不补一遍就永远是 unknown，看不出来"哪镜被改过"。
    这不是认新内容：认的是"当前内容"与现存产物一致，之后内容再变才会判 stale。"""
    n = 0
    if only_ep:
        eps = [only_ep]
    else:
        eps = sorted(m.group(1) for m in
                     (re.match(r"首帧表_(E\d\d)\.json", f) for f in os.listdir(pfile(p, "镜头")))
                     if m)
    for ep in eps:
        for s in shots_of(p, ep):
            for mode, folder in TIER_DIR.items():
                out = pfile(p, "产出", folder, ep, s["name"] + ".mp4")
                if not os.path.exists(out):
                    continue
                key = "%s:%s" % (mode, s["name"])
                rec = stamp_load(p).get(key)
                if rec and rec.get("hash"):
                    continue
                stamp_put(p, key, shot_fingerprint(p, ep, s, mode), {"backfilled": True})
                n += 1
    log(p, "补盖指纹 %d 条" % n)
    return n


def submit_put(p, kind, ep, shot, pid, state="running", extra=None):
    """记一笔"本机 ComfyUI 收到的任务"：kind=frame/video，pid=prompt_id。
    控制台据此把 ComfyUI 的真实队列翻译成"哪一集哪一镜在跑"，而不是一串看不懂的 prompt_id。"""
    fp = pfile(p, "状态", "comfy_submit.json")
    try:
        rows = json.load(open(fp, encoding="utf-8"))
        if not isinstance(rows, list):
            rows = []
    except Exception:
        rows = []
    rows = [r for r in rows if r.get("pid") != pid]
    rec = {"pid": pid, "kind": kind, "ep": ep, "shot": shot, "state": state,
           "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    rec.update(extra or {})
    rows.append(rec)
    rows = rows[-120:]
    try:
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        tmp = fp + ".tmp"
        json.dump(rows, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        os.replace(tmp, fp)
    except Exception:
        pass


def submit_fin(p, pid, state="success", msg=""):
    fp = pfile(p, "状态", "comfy_submit.json")
    try:
        rows = json.load(open(fp, encoding="utf-8"))
    except Exception:
        return
    for r in rows:
        if r.get("pid") == pid:
            r["state"] = state
            r["msg"] = str(msg)[:160]
            r["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        json.dump(rows, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:
        pass


def prog(p, ep, **kw):
    """把这一集的阶段与逐镜结果落盘，/api/ep 与控制台作业中心都读它。"""
    fp = pfile(p, "状态", "进度_%s.json" % ep)
    try:
        d = json.load(open(fp, encoding="utf-8"))
    except Exception:
        d = {}
    d.update(kw)
    d["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    tmp = fp + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, fp)
    return d


LOCK_FP = os.path.join(HERE, "gpu.lock")
_LCK_DEPTH = [0]


def _pid_alive(pid):
    """进程还活着吗。先走 OpenProcess（准），再退到 tasklist 全表扫（慢但兼容）。
    注意 tasklist /FI "PID eq N" 在这台机器上对别的进程一律回"没有匹配的任务"，
    而 text=True 又会因为 GBK 输出在解码线程里抛异常，所以两条路都不能用 text=True。"""
    if not pid:
        return False
    pid = int(pid)
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)      # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            code = ctypes.c_ulong()
            ok = k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return bool(ok) and code.value == 259  # STILL_ACTIVE
    except Exception:
        pass
    try:
        r = subprocess.run(["tasklist", "/NH"], capture_output=True, creationflags=CNW, timeout=20)
        raw = r.stdout or b""
        out = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
        return (" %d " % pid) in out or ("\t%d\t" % pid) in out or out.strip().startswith(str(pid))
    except Exception:
        return True      # 查不了就当作还活着，宁可多等一会儿也不抢卡


def _proc_info(pid):
    """(进程创建时间 FILETIME, exe 文件名)。用来识破 PID 复用：
    Windows 回收 PID 后会把同一个号发给别的进程（常是 svchost），
    只看「号还在不在」会把系统进程当成作业还在跑，锁永远解不开。"""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                                 wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        h = k.OpenProcess(0x1000, False, int(pid))
        if not h:
            return (None, "")
        born = None
        c, e, kt, ut = (wintypes.FILETIME() for _ in range(4))
        if k.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e),
                             ctypes.byref(kt), ctypes.byref(ut)):
            born = (c.dwHighDateTime << 32) | c.dwLowDateTime
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        name = ""
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            name = os.path.basename(buf.value)
        k.CloseHandle(h)
        return (born, name)
    except Exception:
        return (None, "")


def _holder_alive(holder):
    """锁文件里的持有者是否真的是那个还在跑的 worker（而不是被复用了 PID 的别人）。
    判据：能拿到它的创建时间与 exe；拿不到说明号已经不是我方 python 了
    （进程已退出，或号被 svchost 这类更高权限进程占走，OpenProcess 会被拒）。"""
    pid = holder.get("pid")
    if not pid:
        return False
    born, name = _proc_info(pid)
    if not name and born is None:
        return False
    wb = holder.get("born")
    if wb and born and abs(int(born) - int(wb)) > 20000000:   # 2 秒（FILETIME 100ns 单位）
        return False
    we = (holder.get("exe") or "").lower()
    if we:
        if name and name.lower() != we:
            return False
    elif name and not name.lower().startswith("python"):
        return False       # 老锁没有 exe 字段：被系统进程顶了号就当过期
    return True


@contextlib.contextmanager
def gpu_lock(reason="", p=None, wait_s=1800):
    """跨进程 GPU 互斥：同进程内可重入（do_direct 里套 do_render 不会被自己卡住）。
    持有者进程已经死了的锁文件视为过期，直接接管，不用人工删。"""
    if _LCK_DEPTH[0] > 0:
        _LCK_DEPTH[0] += 1
        try:
            yield True
        finally:
            _LCK_DEPTH[0] -= 1
        return
    t0, last_say = time.time(), 0
    while True:
        holder = None
        try:
            holder = json.load(open(LOCK_FP, encoding="utf-8"))
        except Exception:
            holder = None
        if not holder or not _holder_alive(holder):
            break
        if time.time() - t0 > wait_s:
            raise RuntimeError("GPU 被「%s」（PID %s，%s 开始）占着，已等 %.0f 分钟，先停掉那个作业"
                               % (holder.get("reason") or "作业", holder.get("pid"),
                                  holder.get("at") or "?", (time.time() - t0) / 60))
        if time.time() - last_say > 30:
            last_say = time.time()
            if p:
                log(p, "等待 GPU：%s（PID %s）还在跑，已等 %.0f 分钟"
                      % (holder.get("reason") or "作业", holder.get("pid"), (time.time() - t0) / 60))
        time.sleep(5)
    with open(LOCK_FP, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "born": _proc_info(os.getpid())[0],
                   "exe": os.path.basename(sys.executable),
                   "at": time.strftime("%H:%M:%S"), "reason": reason}, f)
    _LCK_DEPTH[0] = 1
    try:
        yield True
    finally:
        _LCK_DEPTH[0] = 0
        try:
            holder = json.load(open(LOCK_FP, encoding="utf-8"))
            if holder.get("pid") == os.getpid():
                os.remove(LOCK_FP)
        except Exception:
            pass


# ---------- ComfyUI ----------
def comfy_up(timeout=6):
    try:
        urllib.request.urlopen(FC + "/system_stats", timeout=timeout).read()
        return True
    except Exception:
        return False


def ensure_comfy(wait_s=180, kick=True):
    """出片前确认 ComfyUI 还活着；挂了就按 recipes.json 的 comfy_launch 原样拉起来。
    返回 (ok, 说明)，说明会写进 run.log，方便判断这次是不是重启过。"""
    if comfy_up():
        return True, "在线"
    L = CFG.get("comfy_launch") or {}
    if not kick or not L.get("py"):
        return False, "ComfyUI 不在线，且没有 comfy_launch 配置"
    logf = L.get("log") or os.path.join(HERE, "comfyui_auto.log")
    line = "\n===== worker 于 %s 拉起 ComfyUI =====\n" % time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(logf, "a", encoding="utf-8") as f:
            f.write(line)
            subprocess.Popen([L["py"]] + list(L.get("args") or []), cwd=L.get("cwd") or HERE,
                             stdout=f, stderr=subprocess.STDOUT, creationflags=CNW)
    except Exception as e:
        return False, "拉起失败：%s" % e
    t0 = time.time()
    while time.time() - t0 < wait_s:
        if comfy_up():
            return True, "已重启（%.0fs 起来）" % (time.time() - t0)
        time.sleep(5)
    return False, "重启 %.0fs 仍未就绪，看 %s" % (wait_s, logf)


_OI = {"at": 0.0, "data": {}}


def object_info(force=False):
    """ComfyUI 节点注册表（缓存 10 分钟；重启后由 ensure_comfy 之外的调用点 force 刷）。"""
    if not force and _OI["data"] and time.time() - _OI["at"] < 600:
        return _OI["data"]
    try:
        data = json.loads(urllib.request.urlopen(FC + "/object_info", timeout=90).read())
        _OI.update({"at": time.time(), "data": data})
        return data
    except Exception as e:
        print("object_info 拉取失败（跳过预校验）：%s" % e)
        return _OI["data"] or {}


def validate(graph, oi=None):
    """提交前按 /object_info 校验：类型是否注册、必填是否齐、数值是否越界、链接去向是否成立。
    返回问题列表（空=可提交）。拿不到注册表就一律放过，绝不因校验本身挡出片。
    目的很实际：报 400 再回头改，等于白等一镜的时间（66~140 s），还要人盯着看。"""
    oi = oi or object_info()
    if not oi:
        return []
    probs = []
    for nid, node in (graph or {}).items():
        ct = node.get("class_type")
        spec = oi.get(ct) or {}
        if not spec:
            probs.append("节点 %s 类型未注册：%s" % (nid, ct))
            continue
        inp = node.get("inputs") or {}
        req = ((spec.get("input") or {}).get("required") or {})
        rk = list(req.keys()) if isinstance(req, dict) else [str(x[0]) for x in req]
        for k in rk:
            if k in inp or "." in k:        # ref_images.ref_image_N 这类动态槽由节点自己展开
                continue
            probs.append("节点 %s(%s) 缺必填输入 %s" % (nid, ct, k))
        n_out = len(spec.get("output") or [])
        for k, v in inp.items():
            if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str):
                if v[0] not in graph:
                    probs.append("节点 %s(%s) 的 %s 指向不存在的节点 %s" % (nid, ct, k, v[0]))
                    continue
                src = (graph[v[0]] or {}).get("class_type")
                so = len(((oi.get(src) or {}).get("output") or []))
                if isinstance(v[1], int) and so and v[1] >= so:
                    probs.append("节点 %s(%s) 的 %s 取 %s#%s 的第 %d 路输出，但该节点只有 %d 路"
                                 % (nid, ct, k, src, v[0], v[1], so))
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool) and isinstance(req, dict):
                meta = req.get(k)
                if isinstance(meta, list) and len(meta) >= 2 and isinstance(meta[1], dict):
                    mn, mx = meta[1].get("min"), meta[1].get("max")
                    if mn is not None and v < mn:
                        probs.append("节点 %s(%s) 的 %s=%s 小于下限 %s" % (nid, ct, k, v, mn))
                    if mx is not None and v > mx:
                        probs.append("节点 %s(%s) 的 %s=%s 大于上限 %s" % (nid, ct, k, v, mx))
    return probs


def post(graph):
    ensure_comfy()
    data = json.dumps({"prompt": graph, "client_id": uuid.uuid4().hex}).encode()
    req = urllib.request.Request(FC + "/prompt", data=data, headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())["prompt_id"]


def wait(pid, timeout=1200, p=None):
    t0, miss, kicks = time.time(), 0, 0
    while time.time() - t0 < timeout:
        try:
            h = json.loads(urllib.request.urlopen(f"{FC}/history/{pid}", timeout=20).read())
            miss = 0
            if pid in h and h[pid]["status"]["status_str"] in ("success", "error"):
                return h[pid]["status"]["status_str"]
        except Exception:
            miss += 1
            if miss > 30:
                # 轮询连不上通常是 ComfyUI 进程没了：原地拉起一次再继续等，不直接判失败
                if kicks < 2 and ensure_comfy():
                    kicks += 1
                    miss = 0
                    if p:
                        log(p, f"ComfyUI 曾失联，已自动重启（第{kicks}次），继续等 {pid[:8]}")
                    continue
                return "poll_failed"
        time.sleep(3)
    return "timeout"


def lock_of(p):
    try:
        return json.load(open(pfile(p, "项目设定", "世界锁定.json"), encoding="utf-8"))
    except Exception:
        return None


def lock_en(p):
    """给视频提示词用的英文时代锚，跟中文首帧锁定同一份配置。
    只写"是什么时代"，不列举现代物也不列举"不许出现"——一列举就会被模型当指令照抄。"""
    L = lock_of(p)
    if not L:
        return ""
    anchor = (L.get("anchor_en") or L.get("era_en") or "").strip()
    if not anchor:
        return ""
    mode = (L.get("mode") or "").lower()
    if not mode:   # 老项目没写 mode：按时代描述自己判断，别把现代剧写进"朝代"
        mode = "modern" if ("当代" in (L.get("era") or "")
                            or "present-day" in anchor.lower()) else "period"
    if mode == "modern":
        return ("Present-day China. Wardrobe, props and set dressing follow the reference images, "
                "never this sentence.").strip()
    return ("Set in %s. Wardrobe, props and set dressing follow the reference images, never this sentence."
            % anchor).strip()


def lock_head(p):
    """首帧提示词最前面的时代锚，按 lock_level 分三档。
    lite（默认）只带 anchor_zh 一句；standard 加前 3 条器物锚；full 才带禁用清单。
    禁用清单同屏出现只会把概念喂给模型，默认排除。"""
    L = lock_of(p) or {}
    if not L:
        return ""
    anchor = (L.get("anchor_zh") or L.get("era") or "").strip()
    if not anchor:
        return ""
    lvl = (L.get("lock_level") or "lite").lower()
    if lvl == "full":
        must = "、".join((L.get("must_zh") or [])[:4])
        ban = "、".join((L.get("ban_zh") or [])[:14])
        out = "【时代锁定】%s。" % anchor
        if must:
            out += "器物用：%s。" % must.replace("：", "，")
        if ban:
            out += "严禁出现%s等年代错置元素。" % ban
        return out
    if lvl == "standard":
        tags = []
        for m in (L.get("must_zh") or [])[:3]:
            tags.append(m.split("：")[0].split(":")[0].strip())
        out = "【时代】%s" % anchor
        if tags:
            out += "，%s" % "、".join(t for t in tags if t)
        return out + "。"
    return "【时代】%s。" % anchor


def pace_cfg():
    return CFG.get("speech_pace") or {"cps": 4.6, "max_line_sec": 5.0, "gap_sec": 0.18}


def clean_line(t):
    return re.sub(r"[，。？！、,.?!…—\s“”\"'‘’]", "", t or "")


def split_speech(txt, max_sec, cps):
    """台词按标点切成 ≤max_sec 的短句：先按句号/问号/叹号，再按逗号，实在过长硬切。
    返回句子列表，保证每句念完 ≤ 5 s。"""
    txt = (txt or "").strip()
    if not txt:
        return []
    limit = max(int(max_sec * cps), 6)
    parts = [x for x in re.split(r"(?<=[。！？!?；;])", txt) if x.strip()]
    out = []
    for p in parts:
        p = p.strip()
        if len(clean_line(p)) <= limit:
            out.append(p)
            continue
        subs = [x for x in re.split(r"(?<=[，,、：:—])", p) if x.strip()]
        buf = ""
        for s2 in subs:
            if len(clean_line(buf + s2)) <= limit:
                buf += s2
                continue
            if buf:
                out.append(buf)
            buf = s2
            while len(clean_line(buf)) > limit:
                cut = limit
                out.append(buf[:cut])
                buf = buf[cut:]
        if buf:
            out.append(buf)
    return [x for x in out if clean_line(x)]


def line_seconds(txt):
    """这句台词按自然语速念完大约几秒（用来判断是否超 5 秒、是否超镜长）。"""
    return round(len(clean_line(txt)) / pace_cfg()["cps"], 2)


def _auto_motion(s):
    """motion_en 为空时的兜底动作段（H3 要求 I2VA 有"首帧锚定 → 动作起始 → 连贯发展"）。
    只写镜头语法与"延续进行中的动作"，不编剧情；景别从画面正文里取，运镜按镜名派生种子稳定选择，
    同一镜每次重跑同一条，不同镜不撞同一句。"""
    f = s.get("frame") or ""
    size = "Medium shot"
    for k, v in (("特写", "Close-up"), ("近景", "Medium close-up"), ("全景", "Wide shot"),
                 ("远景", "Extreme wide shot"), ("中景", "Medium shot"), ("过肩", "Over-the-shoulder shot")):
        if k in f:
            size = v
            break
    moves = ["pushes in with small amplitude at slow speed",
             "trucks right with small amplitude at slow speed",
             "arcs around the subject with small amplitude at slow speed",
             "pedestals up with small amplitude at slow speed",
             "tracks the subject with a slow steady move",
             "tilts up slowly with small amplitude"]
    mv = moves[seed_for(s.get("name", "")) % len(moves)]
    return ("%s: the subject keeps the framing, position and appearance of <Picture 1> and lets the action "
            "already underway at 0.00 seconds continue; the eyes and body weight shift slightly as it develops. "
            "The camera %s." % (size, mv))


def loc_pass(p, ep):
    """只补地点上下文（loc / sec），不动 refs、不动已出的首帧。
    一集拆成多镜后，H3 每条 prompt 都是独立的一次生成，上一镜在哪个屋它并不知道；
    loc 是唯一能把"这是顾宅花园不是电梯口"传给视频侧的低成本锚点。"""
    sp = pfile(p, "镜头", f"首帧表_{ep}.json")
    if not os.path.exists(sp):
        return 0
    d = json.load(open(sp, encoding="utf-8"))
    secs = script_scenes(p, ep)
    if not secs:
        return 0
    lo, n = 0, 0
    for s in d.get("shots", []):
        if (s.get("loc") or "").strip():
            continue
        body = ((s.get("frame") or "") + " " + (s.get("line") or "")).strip()
        i, _sc = _sec_pick(secs, body, lo)
        if i < 0:
            continue
        lo = i
        head = secs[i][0]
        s["loc"] = _loc_text(head)
        m = re.search(r"SC\d{3}", head)
        if m:
            s["sec"] = m.group(0)
        n += 1
    if n:
        bak = sp + ".bak_" + time.strftime("%Y%m%d_%H%M%S")
        shutil.copy2(sp, bak)
        json.dump(d, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


def proj_en(p):
    """项目级英文词表（项目设定/提示词英文.json）：speakers / scenes / looks。
    recipes.json 里的这几张表是按项目写的，跨项目复用会把《假钦差》的镜头写成现代别墅玄关。"""
    if not p:
        return {}
    key = "_pj_" + p
    if key in globals():
        return globals()[key]
    try:
        d = json.load(open(pfile(p, "项目设定", "提示词英文.json"), encoding="utf-8"))
    except Exception:
        d = {}
    globals()[key] = d
    return d


def speakers_of(p):
    d = (proj_en(p).get("speakers") or {})
    return d if d else SPEAKERS


def scenes_of(p):
    d = (proj_en(p).get("scenes") or {})
    return d if d else (CFG.get("scene_en") or {})


def looks_of(p):
    d = (proj_en(p).get("looks") or {})
    return d if d else (CFG.get("looks_en") or {})


def h3_prompt(s, p=None):
    """按 H3 官方 I2VA 结构组装 prompt：对齐指令 + 三字段。
    主体必须是英文——实测把中文动作描述放进 integrated_multimodal_description，
    模型会把它当台词念出来（置信度 1.0 地念"说完继续转身要走"）。
    台词按标点自动切成 ≤5 s 的短句，每句单独一个 <d>，并写明起念时间，避免一口气念长句拖慢整体。
    """
    dur = max(s.get("len", 124) / 24.0, 1.0)
    body = (s.get("motion_en") or "").strip() or _auto_motion(s)
    vo_raw = s.get("vo")
    vo_on = bool(vo_raw)
    vo_txt = vo_raw if isinstance(vo_raw, str) else ""
    segs = parse_line(s.get("line") or vo_txt or "")
    pc = pace_cfg()
    cps, maxl, gap = float(pc.get("cps", 5.0)), float(pc.get("max_line_sec", 5.0)), float(pc.get("gap_sec", 0.18))
    lcps = float(pc.get("line_cps", 6.0))
    spec, cur = [], 0.50
    prev_who = None
    spk = speakers_of(p)
    for i, (who, txt) in enumerate(segs):
        sp = spk.get(who) or spk.get("_default") or SPEAKERS.get("_default") or {}
        desc_ = sp.get("desc", "a person")
        pieces = split_speech(txt, maxl, cps)
        for j, piece in enumerate(pieces):
            speak = max(len(clean_line(piece)) / lcps, 0.30)
            speak = min(speak, maxl)
            first = (i == 0 and j == 0)
            head = "At " if first else "Then at "
            same = (prev_who == who)
            win = "%.2f seconds" % cur
            if vo_on:
                who_txt = ("the same speaker (%s) continues and" % sp.get("id", "S0")) if same else \
                          ("%s (%s)" % (desc_, sp.get("id", "S0")))
                spec.append("%s%s, %s says in an off-screen voiceover: "
                            "<d>[Chinese] %s</d> while the lips of the character on screen stay completely closed."
                            % (head, win, who_txt, piece))
            else:
                if same:
                    spec.append("%s%s, the same speaker (%s) continues, %s, and says: <d>[Chinese] %s</d>"
                                % (head, win, sp.get("id", "S0"),
                                   sp.get("delivery", "at a natural everyday pace"), piece))
                else:
                    spec.append("%s%s, %s (%s) speaks, %s, and says: <d>[Chinese] %s</d>"
                                % (head, win, desc_, sp.get("id", "S0"),
                                   sp.get("delivery", "at a natural everyday pace"), piece))
            cur += speak + gap
            prev_who = who
    over = cur > dur - 0.12
    desc = "[Shot 1] Live-action, cinematic, 9:16 vertical. "
    lk = (lock_en(p) + " ") if p and lock_en(p) else ""
    desc += lk
    if body:
        desc += body + " "
    else:
        desc += ("Keep the exact framing, subjects, wardrobe, props and lighting of <Picture 1>, and let the "
                 "action already in progress at 0.00 seconds continue forward naturally. ")
    # 资产上下文：一集拆成多镜后，每一条 prompt 都要自己把"这是同一个地方、同一身衣服、
    # 同一批道具"说清楚——H3 只看这一镜的首帧，上一镜的上下文它并不知道。
    refs_ = s.get("refs") or []
    scen_en = scenes_of(p)
    looks_ = looks_of(p)
    syn = SCENE_SYN if not (proj_en(p).get("scenes")) else {}
    scen = next((r for r in refs_ if r in scen_en), "")
    if not scen and (s.get("loc") or "").strip():
        # 没挂场景图不等于没有地点：分场标题里的"县衙二堂"也能给出英文场景锚，
        # 让这一镜和上一镜说成同一个空间（不新增参考图，不动已出的首帧）。
        scen = _scene_of_head(s["loc"], scen_en, syn)
    has_person_ref = any(r in looks_ for r in refs_)
    names_ = [n for n in looks_ if n in ((s.get("line") or "") + (s.get("frame") or ""))]
    ctx = []
    if scen and scen in scen_en:
        ctx.append("Scene: %s, with the same set, materials and light as the previous shot."
                   % scen_en[scen])
    elif (s.get("loc") or "").strip():
        ctx.append("Scene: the same room and the same set as <Picture 1> and the previous shot, "
                   "with no change of location inside the shot.")
    if has_person_ref:
        ctx.append("Wardrobe and identity: every on-screen character keeps the exact face, hair, outfit, "
                   "accessories and prop appearance of <Picture 1> and the previous shot; no costume change, "
                   "no added coat or layers, no swapped actor, no extra people.")
    elif names_:
        nm_en = (proj_en(p).get("names_en") or {})
        ctx.append("Wardrobe and identity: " + "; ".join(
            "%s wears %s" % (nm_en.get(n, "the on-screen character"), looks_[n]) for n in names_[:2]) +
                   ", exactly as in the previous shot; no costume change, no added coat or layers, no extra people.")
    if ctx:
        desc += " ".join(ctx) + " "
    cont = (s.get("continuity_en") or "").strip()
    if cont.lower().startswith("continuity:"):
        cont = cont.split(":", 1)[1].strip()
    if cont:
        desc += "Continuity: " + cont.rstrip("。") + " "
    if spec:
        desc += " " + " ".join(spec)
        desc += (" Every line is delivered back to back at a natural conversational pace — slightly brisk,"
                 " syllables tight, almost no pause between sentences; never a slow drawl, never a"
                 " broadcast announcer cadence, never padding each syllable. Each line is spoken inside"
                 " the seconds given above and then stops — do not stretch one short line across the whole"
                 " shot, and do not add any hum, filler or trailing sigh after it. All spoken words finish"
                 " before %.1f seconds. The mouth of every on-screen speaker moves exactly with the line."
                 % max(dur - 0.25, 1.0))
        desc += " Only the words inside the <d>...</d> blocks are spoken; never read this description aloud."
        desc += (" The dialogue is AUDIO ONLY: do not draw, burn in, or overlay any subtitle, caption,"
                 " lower-third or on-screen text of any kind anywhere in the frame, and never write the"
                 " spoken words into the picture. No signage, no watermark, no logo.")
    else:
        # 无台词镜：H3 会自己补一句听不懂的人话（ASR 已多次抓到）。
        # 除了正面描述"只有环境音"、逐个点名否定人声，还要把"read aloud / dialogue AUDIO ONLY"
        # 这类会诱导发声的词整段删掉——它们本身就是很硬的发声暗示。
        desc += (" This is a silent shot: there is no dialogue and nobody speaks. No voice, no whisper,"
                 " no mumble, no breathy vocalization and no sigh; only ambient room tone. Every on-screen"
                 " character keeps their mouth still and does not move their lips.")
        desc += (" There is no spoken audio anywhere in this shot — not on screen, not off screen, not in"
                 " the background. No subtitles, captions, lower-thirds or on-screen text of any kind;"
                 " never draw any text into the frame. No signage, no watermark, no logo.")
    if no_music():
        # 声音口径：可以有对白、可以有音效，但不许铺背景音乐。
        desc += (" Sound is diegetic only: whatever the scene contains, nothing else. There is no"
                 " background music, no score and no soundtrack anywhere in this video; no instrument"
                 " plays under the scene.")
    if over and p:
        if cur > dur:
            log(p, f"{s.get('name','?')} 台词 {cur:.1f}s 超过镜长 {dur:.1f}s，建议拆镜或压台词")
        else:
            log(p, f"{s.get('name','?')} 台词 {cur:.1f}s 顶满镜长 {dur:.1f}s，建议删字留出半秒气口")
    amb = s.get("sound") or _bed(s.get("refs"), "sound_beds")
    # 声音口径（用户定）：允许对白与音效，禁止背景音乐。
    # 1) 环境音里的钢琴/弦乐/旋律从句一律摘掉（法式餐厅的 "soft piano" 就是背景乐）；
    # 2) 无台词镜再把人声词从句摘掉，避免 H3 自编背景人语。
    amb = _clean_bed(amb, silent=not spec)
    music = "N/A" if no_music() else (s.get("music") or _bed(s.get("refs"), "music_beds"))
    return (
        "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.\n\n"
        "integrated_multimodal_description: " + desc + "\n\n"
        "overall_soundscape: " + amb + "\n\n"
        "non_diegetic_music: " + music
    )


def no_music():
    """声音口径：recipes.audio_policy.music == "none" 时彻底禁掉非叙事配乐（默认视为禁）。"""
    pol = CFG.get("audio_policy") or {}
    return str(pol.get("music", "none")).lower() != "allow"


def _clean_bed(text, silent=False):
    """环境音清洗：永远摘掉背景音乐从句；silent=True 时再摘掉人声从句。"""
    import re as _re
    music = ("piano", "music", "melody", "melodies", "strings", "violin", "cello", "guitar",
             "soundtrack", "score", "orchestra", "synth", "beat")
    voice = ("murmur", "murmurs", "chatter", "conversation", "conversations", "voices", "voice",
             "talking", "singing", "humming", "whisper", "laugh", "laughs", "crowd")
    drop = music + (voice if silent else ())
    parts = [_re.sub(r"\ba |\ban |\bthe ", "", x.strip().strip(".")) for x in (text or "").split(",")]
    keep = [x for x in parts if x and not any(w in x.lower() for w in drop)]
    if not keep:
        return "Quiet room tone, no voices." if silent else "Quiet room tone."
    out = ", ".join(keep) + "."
    return out + (" No voices." if silent else "")


def _no_voice_bed(text):
    """兼容旧调用：等价于 silent=True 的 _clean_bed。"""
    return _clean_bed(text, silent=True)


def _bed(refs, key):
    """按首帧表的 refs（人物/场景名）挑一条环境声或配乐底；没有就返回 N/A 或通用一句。"""
    beds = CFG.get(key) or {}
    label = " ".join(refs or [])
    for k, v in beds.items():
        if k.startswith("_") or k in ("default", "N/A"):
            continue
        if k in label:
            return v
    return beds.get("_default") or ("N/A" if key == "music_beds" else "Quiet ambience.")


def seed_for(name):
    """按镜名派生稳定种子：同一镜每次重跑同一种子（可复现），不同镜各不相同。
    原来固定 noise_seed=0，同一镜重跑必然出同一条片，"换一版"其实什么也没换。"""
    d = hashlib.sha256(("h3:" + str(name)).encode("utf-8")).digest()
    return int.from_bytes(d[:6], "big") % (2 ** 48)


def graph(shot, length, prompt, mode, save_name, refs=None, last=None, seed=None):
    r = CFG["recipes"][mode]
    nodes = {}

    def add(nid, typ, inputs):
        nodes[nid] = {"class_type": typ, "inputs": inputs}

    add("1", "UNETLoader", {"unet_name": r["unet"], "weight_dtype": "default"})
    model = ["1", 0]
    if r.get("lora"):
        add("2", "LoraLoaderModelOnly", {"model": model, "lora_name": r["lora"],
                                        "strength_model": r.get("lora_str", 1.0)})
        model = ["2", 0]
    if r.get("dwd_adapter"):
        add("2c", "Load LakonLab Adapter", {"model": model, "adapter_name": r["dwd_adapter"],
                                           "adapter_strength": r.get("dwd_str", 1)})
        model = ["2c", 0]
    if r.get("sigma_shift"):
        add("2a", "MiniMaxH3SigmaShift", {"model": model, "shift_video": r["sigma_shift"][0],
                                         "shift_audio": r["sigma_shift"][1]})
        model = ["2a", 0]
    if r.get("block_sparse"):
        add("2b", "BlockSparseAttention", {
            "model": model, "selection": "sol-attn", "selection.tau": 1,
            "start_percent": 0, "end_percent": 1, "dense_blocks": "0, 1",
            "min_tokens": 12288, "extra_tokens": 0,
            "sink_conditioning": "exact_kv_and_rows", "verbose": False})
        model = ["2b", 0]

    add("3", "VAELoader", {"vae_name": r["vae"]})
    add("4", "VAELoader", {"vae_name": "minimax_h3_audio_vae_fp32.safetensors"})
    add("5", "CLIPLoader", {"clip_name": r["clip"], "type": "minimax", "device": "default"})
    add("6", "LoadImage", {"image": f"首帧_{shot}.png"})
    if r.get("mode") == "ref2va":
        add("7", "MiniMaxH3ReferenceToVideo", {
            "clip": ["5", 0], "vae": ["3", 0], "audio_vae": ["4", 0], "prompt": prompt,
            "width": r["width"], "height": r["height"], "length": length,
            "ref_image_size": r.get("ref_image_size", "match")})
        for i, fn in enumerate(refs or []):
            nid = "6r%d" % i
            add(nid, "LoadImage", {"image": fn})
            nodes["7"]["inputs"]["ref_images.ref_image_%d" % i] = [nid, 0]
    else:
        first = ["6", 0]
        if r.get("mode") == "flf":
            rw, rh = r["width"], r["height"]
            add("6rf", "ImageResizeKJv2", {"image": ["6", 0], "width": rw, "height": rh,
                                           "upscale_method": "lanczos", "keep_proportion": "crop",
                                           "pad_color": "0, 0, 0", "crop_position": "center",
                                           "divisible_by": 32, "device": "cpu"})
            first = ["6rf", 0]
        add("7", "MiniMaxH3ImageToVideo", {
            "clip": ["5", 0], "vae": ["3", 0], "prompt": prompt,
            "width": r["width"], "height": r["height"], "length": length, "first_frame": first})
        if r.get("mode") == "flf" and last:
            add("6l", "LoadImage", {"image": last})
            add("6lr", "ImageResizeKJv2", {"image": ["6l", 0], "width": r["width"], "height": r["height"],
                                           "upscale_method": "lanczos", "keep_proportion": "crop",
                                           "pad_color": "0, 0, 0", "crop_position": "center",
                                           "divisible_by": 32, "device": "cpu"})
            nodes["7"]["inputs"]["last_frame"] = ["6lr", 0]

    if r.get("pi_flow"):
        pf = r["pi_flow"]
        add("9", "pi-Flow Scheduler", {
            "model": model, "steps": pf["steps"],
            "min_raw_t": pf.get("min_raw_t", 0.0),
            "max_raw_t": pf["max_raw_t"],
            "final_step_size_scale": pf.get("final_step_size_scale", 0.6)})
        sig = ["9", 0]
        add("11", "BasicGuider", {"model": model, "conditioning": ["7", 0]})
    elif r.get("sigmas"):
        add("9", "ManualSigmas", {"sigmas": r["sigmas"]})
        sig = ["9", 0]
        add("11", "BasicGuider", {"model": model, "conditioning": ["7", 0]})
    else:
        add("9", "BasicScheduler", {"model": model, "scheduler": r["sched"],
                                    "steps": r["steps"], "denoise": 1.0})
        sig = ["9", 0]
        add("11", "BasicGuider", {"model": model, "conditioning": ["7", 0]})

    add("8", "KSamplerSelect", {"sampler_name": r["sampler"]})
    add("10", "RandomNoise", {"noise_seed": int(seed) if seed is not None else seed_for(shot)})
    add("12", "SamplerCustomAdvanced", {"noise": ["10", 0], "guider": ["11", 0],
                                        "sampler": ["8", 0], "sigmas": sig,
                                        "latent_image": ["7", 1]})
    if r.get("decode") == "dwd":
        add("13", "DWD Decode", {"samples": ["12", 0]})
    else:
        add("13", "VAEDecode", {"samples": ["12", 0], "vae": ["3", 0]})
    add("14", "VAEDecodeAudio", {"samples": ["12", 0], "vae": ["4", 0]})
    add("15", "CreateVideo", {"images": ["13", 0], "audio": ["14", 0], "fps": 24, "bit_depth": 8})
    add("16", "H3SaveVideo", {"video": ["15", 0], "save_path": save_name})
    return nodes


def shot_refs(p, s, ep=None):
    """多角色/全参考档的参考图：首帧在前（<Picture 1>），人物/场景/道具按 refs 顺序补 <Picture 2..n>。
    同一角色有多个造型时按「镜头 looks > 该集区间 > 默认」解析（assets.resolve_file）。"""
    names = [f"首帧_{s['name']}.png"]
    seen = set()
    for who in (s.get("refs") or []):
        for kind in ("人物", "场景", "道具"):
            fp = A.resolve_file(p, kind, who, ep, s)
            if not fp:
                continue
            if os.path.normcase(fp) in seen:
                continue
            seen.add(os.path.normcase(fp))
            fn = "参考_%s_%s" % (who, os.path.basename(fp))
            shutil.copy2(fp, os.path.join(INP, fn))
            names.append(fn)
            break
    return names


def shot_ref_meta(p, s, ep=None):
    """与 shot_refs 同序的参考图语义：[(kind, name)]，不含首帧。
    给 Ref2VA 六段式的 subject_definitions 用——<Picture 2..n> 必须逐张说清是谁/是什么。"""
    out, seen = [], set()
    for who in (s.get("refs") or []):
        for kind in ("人物", "场景", "道具"):
            fp = A.resolve_file(p, kind, who, ep, s)
            if not fp:
                continue
            if os.path.normcase(fp) in seen:
                continue
            seen.add(os.path.normcase(fp))
            out.append((kind, who))
            break
    return out


def h3_prompt_ref(s, p, metas):
    """Ref2VA 全参考档的六段式：subject_definitions / summary / retention_analysis /
    detailed_description / overall_soundscape / non_diegetic_music。
    首帧是 <Picture 1>，metas 按 shot_refs 顺序对应 <Picture 2..n>。
    I2VA 那份三段式在 ref2va 档缺了"第 2 张图是谁"，模型会把人参考图当装饰忽略。"""
    base = h3_prompt(s, p)
    body = base.split("integrated_multimodal_description: ", 1)[1]
    desc, rest = body.split("\n\noverall_soundscape: ", 1)
    amb, music = rest.split("\n\nnon_diegetic_music: ", 1)
    subs, ret = [], []
    for i, (kind, name) in enumerate(metas, start=2):
        sid = len(subs) + 1
        if kind == "人物":
            subs.append("<Subject %d> is an on-screen character whose face, hair, build and wardrobe "
                        "are fully taken from <Picture %d>." % (sid, i))
            ret.append("<Subject %d> is fully preserved in identity and costume from the first to the last frame." % sid)
        elif kind == "场景":
            subs.append("<Subject %d> is the location set, its materials and its lighting, "
                        "taken from <Picture %d>." % (sid, i))
            ret.append("<Subject %d> is reused as the fixed set and light of the shot." % sid)
        else:
            subs.append("<Subject %d> is the key prop, with its shape, material and color "
                        "taken from <Picture %d>." % (sid, i))
            ret.append("<Subject %d> is fully preserved as a physical prop." % sid)
    dur = max((s.get("len") or 124) / 24.0, 1.0)
    summary = ("A live-action vertical shot of %.2f seconds keeps the framing, space and light of <Picture 1> "
               "and places the referenced subjects in that same space, with the action continuing from "
               "0.00 seconds to the end of the shot." % dur)
    return (
        "subject_definitions: " + " ".join(subs) + "\n\n"
        "summary: " + summary + "\n\n"
        "retention_analysis: " + " ".join(ret) + "\n\n"
        "detailed_description: " + desc.strip() + "\n\n"
        "overall_soundscape: " + amb.strip() + "\n\n"
        "non_diegetic_music: " + music.strip()
    )


REF_PLAN = {"P02", "P03", "P06", "F02", "F03", "F06"}   # 走 ref2va 的编号


def h3_for(p, s):
    """视频提示词的统一入口：人工改写稿 > Ref2VA 六段式（多参考图档）> I2VA 三段式。"""
    ov = (s.get("h3_prompt_override") or "").strip()
    if ov:
        return ov
    plan = str(s.get("plan") or "")
    pid = plan.split("/")[0].strip() if "/" in plan else ""
    if pid in REF_PLAN:
        metas = shot_ref_meta(p, s)
        if metas:
            return h3_prompt_ref(s, p, metas)
    return h3_prompt(s, p)


def shot_last(p, ep, s, ss):
    """首尾帧档的尾帧：优先用 尾帧_<镜名>.png；没有就取下一镜的首帧当落点。"""
    own = pfile(p, "镜头", "尾帧", "尾帧_%s.png" % s["name"])
    if os.path.exists(own):
        fn = "尾帧_%s.png" % s["name"]
        shutil.copy2(own, os.path.join(INP, fn))
        return fn
    idx = [x["name"] for x in ss].index(s["name"])
    if idx + 1 >= len(ss):
        return None
    nxt_s = ss[idx + 1]
    # 跨场次不接帧：模型被迫在两个不同空间之间做形变会溶解；让下一镜重新建场
    a = s.get("sec") or s.get("scene") or s.get("loc")
    b = nxt_s.get("sec") or nxt_s.get("scene") or nxt_s.get("loc")
    if a and b and a != b:
        log(p, f"{s['name']} 与下一镜不同场（{a} -> {b}），跳过首尾帧衔接")
        return None
    nxt = nxt_s["name"]
    fp = pfile(p, "镜头", "首帧", "首帧_%s.png" % nxt)
    if not os.path.exists(fp):
        return None
    fn = "尾帧_%s.png" % s["name"]
    shutil.copy2(fp, os.path.join(INP, fn))
    return fn


def plan_recipe(p, s, tier):
    """按分镜的 plan 字段（"P02/F02"）取该档的 recipe key；取不到就返回 None 走默认档。"""
    if tier not in ("preview", "final"):
        return None
    plan = str(s.get("plan") or "").strip()
    if "/" not in plan:
        return None
    pid = plan.split("/")[0 if tier == "preview" else 1].strip()
    try:
        reg = json.load(open(os.path.join(HERE, "方案注册表.json"), encoding="utf-8"))
    except Exception:
        return None
    sc = (reg.get("schemes") or {}).get(pid) or {}
    rk = sc.get("recipe")
    return rk if rk in CFG.get("recipes", {}) else None


def render_shot(p, ep, s, mode, retry=3, ss=None, recipe=None):
    # mode = 产出归口（预览/正式/多角色…，决定目录与统计）
    # recipe = 方案注册表里的档位（P02→r2v_preview 之类）；不传则等同 mode
    name = s["name"]
    rkey = recipe if recipe in CFG["recipes"] else mode
    first = pfile(p, "镜头", "首帧", f"首帧_{name}.png")
    if not os.path.exists(first):
        log(p, f"{name} {mode} 跳过：还没有首帧图，先在编辑器里生成/上传首帧")
        return False, "缺首帧"
    shutil.copy2(first, os.path.join(INP, f"首帧_{name}.png"))
    rcfg = CFG["recipes"][rkey]
    refs = shot_refs(p, s) if rcfg.get("mode") == "ref2va" else None
    last = shot_last(p, ep, s, ss or shots_of(p, ep)) if rcfg.get("mode") == "flf" else None
    if rcfg.get("mode") == "flf" and not last:
        return False, "缺尾帧（且无下一镜首帧可用）"
    st = state_load(p)
    up, why = ensure_comfy()
    if not up:
        log(p, f"{name} {mode} 未出片：{why}")
        return False, "ComfyUI 不在线"
    sd = s.get("seed") or seed_for(name)
    tag = f"_factory_{p}_{name}_{mode}" if rkey == mode else f"_factory_{p}_{name}_{mode}_{rkey}"
    prompt = h3_for(p, s)
    g = graph(name, s["len"], prompt, rkey, tag, refs=refs, last=last, seed=sd)
    probs = validate(g)          # 提交前拦一次：图有问题就别占 GPU，也别等到 400 才知道
    if probs:
        msg = "；".join(probs[:6])
        log(p, f"{name} {mode} 图校验未过，不提交：{msg}")
        return False, "图校验未过：" + msg
    for i in range(1, retry + 1):
        t0 = time.time()
        try:
            pid = post(g)
            submit_put(p, "video", ep, name, pid, extra={"mode": mode})
            status = wait(pid, p=p)
        except Exception as e:
            pid = ""
            status, err = "exception", str(e)
        if pid:
            submit_fin(p, pid, "success" if status == "success" else "failed", status)
        src = os.path.join(OUT, tag + ".mp4")
        if status != "success" and os.path.exists(src) and os.path.getmtime(src) > t0:
            status = "success"
        if status == "success":
            dst_dir = pfile(p, "产出", TIER_DIR.get(mode, "预览"), ep)
            os.makedirs(dst_dir, exist_ok=True)
            dst = os.path.join(dst_dir, name + ".mp4")
            if NATIVE_AUDIO:
                shutil.copy2(src, dst)   # 原生音轨模式：画面与模型自带语音一起留下
            else:
                vo_shot(src, s.get("line", ""), dst)
            st["shots"][f"{mode}:{name}"] = {"ok": True, "min": round((time.time() - t0) / 60, 2),
                                             "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            state_save(p, st)
            cost_add(p, ep, name, mode, (time.time() - t0) / 60, True)
            log(p, f"{name} {mode} 完成 {(time.time()-t0)/60:.1f}min · seed {sd}")
            return True, "ok"
        log(p, f"{name} {mode} 第{i}次失败 {status}"
              + (("：" + err[:300]) if status == "exception" else ""))
        cost_add(p, ep, name, mode, (time.time() - t0) / 60, False)
        time.sleep(15)
    st["shots"][f"{mode}:{name}"] = {"ok": False}
    state_save(p, st)
    return False, "失败"


def review_gate(p, ep):
    """整集正式档准入：通过率达标且没有待处理的退回。与 serve.py 的 gate() 同一口径。"""
    fp = pfile(p, "状态", "review.json")
    rv = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}
    ss = shots_of(p, ep)
    acc = sum(1 for s in ss if rv.get(s["name"], {}).get("state") == "accepted")
    rej = [s["name"] for s in ss if rv.get(s["name"], {}).get("state") == "rejected"]
    ratio = float(CFG.get("gate", {}).get("final_accept_ratio", 0.8))
    need = int(-(-len(ss) * ratio // 1)) if ss else 0
    return bool(ss) and acc >= need and not rej, acc, need, rej


def cost_add(p, ep, shot, tier, minutes, ok):
    """成本与返工计量：每镜每档的耗时、尝试次数、失败次数，按集汇总。"""
    fp = pfile(p, "状态", "cost_%s.json" % ep)
    d = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {"ep": ep, "shots": {}}
    k = "%s:%s" % (tier, shot)
    r = d["shots"].setdefault(k, {"shot": shot, "tier": tier, "min": 0.0, "attempts": 0, "failed": 0})
    r["min"] = round(r["min"] + minutes, 2)
    r["attempts"] += 1
    r["failed"] += 0 if ok else 1
    r["at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    d["total_min"] = round(sum(v["min"] for v in d["shots"].values()), 2)
    d["total_attempts"] = sum(v["attempts"] for v in d["shots"].values())
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def do_render(p, ep, mode, only=None, force=False, gate=True):
    ss = shots_of(p, ep)
    if not ss:
        log(p, f"{ep} 无镜头表")
        return
    if gate and mode == "final" and not only and not force:
        ok, acc, need, rej = review_gate(p, ep)
        if not ok:
            log(p, f"{ep} 正式档被审片门拦住：通过 {acc}/{len(ss)}，需 {need}"
                   + (f"，退回 {len(rej)} 镜" if rej else ""))
            return
    todo = [s for s in ss if not only or s["name"] in only]
    plan, skip = [], []
    for s in todo:
        ok, why, h = shot_ready(p, ep, s, mode, force=force)
        (skip if ok else plan).append((s, why, h))
    log(p, f"{ep} {mode} 计划 {len(plan)} 镜，跳过 {len(skip)} 镜（指纹一致 / 已出片）")
    base = {"stage": "render", "mode": mode, "total": len(todo),
            "plan": [x[0]["name"] for x in plan], "skipped": [x[0]["name"] for x in skip],
            "done": [], "failed": [], "blocked": []}
    prog(p, ep, **base)
    done, failed, blocked = [], [], []
    with gpu_lock("%s %s" % (ep, mode), p=p):
        for i, (s, why, h) in enumerate(plan, 1):
            if why and why != "缺片":
                log(p, f"{s['name']} 重跑原因：{why}")
            ok, msg = render_shot(p, ep, s, mode, ss=ss, recipe=plan_recipe(p, s, mode))
            if ok:
                done.append(s["name"])
                stamp_put(p, "%s:%s" % (mode, s["name"]), h, {"sec": None})
            elif msg == "失败":
                failed.append([s["name"], msg])
                log(p, f"{s['name']} {mode} 未出片：{msg}")
            else:
                blocked.append([s["name"], msg])
                log(p, f"{s['name']} {mode} 未出片：{msg}")
            prog(p, ep, shot="%d/%d" % (i, len(plan)), done=done,
                 failed=failed, blocked=blocked, **{k: base[k] for k in ("stage", "mode", "total", "plan", "skipped")})
    prog(p, ep, stage="render-done", mode=mode,
         done=done, failed=failed, blocked=blocked,
         total=len(todo), plan=base["plan"], skipped=base["skipped"], shot="")
    log(p, f"{ep} {mode} 结束 {len(done)}/{len(plan)}（跳过 {len(skip)}）")
    # 出片即校准语速：H3 的语速方差很大（同一段 9 字能念 1.5 s 也能拖到 5 s），
    # 光靠提示词压不住，必须在每集渲完立刻跑一遍 atempo，否则慢了没人管。
    if mode in ("preview", "final") and any(((x[0].get("line") or "").strip()) for x in plan):
        try:
            do_pace(p, ep, mode, force=True)
        except Exception as ex:
            log(p, f"{ep} 语速校准异常（不影响已出片）：{ex}")


# ---------- 配音 ----------
def dur_of(path):
    r = _run([FF, "-hide_banner", "-i", path], capture_output=True,
                       encoding="utf-8", errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def voice_spec(who):
    """音色 + 语速 + 音高；允许老式写法（只给一个 voice 字符串）。"""
    pool = CFG.get("voices") or {}
    v = pool.get(who) or pool.get("_default") or "zh-CN-XiaoxiaoNeural"
    if isinstance(v, str):
        return {"voice": v, "rate": "-6%", "pitch": "+0Hz"}
    return {"voice": v.get("voice", "zh-CN-XiaoxiaoNeural"),
            "rate": v.get("rate", "-6%"), "pitch": v.get("pitch", "+0Hz")}


def tts(text, spec, wav, retry=2):
    """edge-tts 合成一句；首轮失败退回默认音色再试。"""
    async def go(sp):
        import edge_tts
        kw = {"rate": sp.get("rate", "-6%")}
        if sp.get("pitch") and sp["pitch"].replace("+", "") not in ("0Hz", "0"):
            kw["pitch"] = sp["pitch"]
        await edge_tts.Communicate(text, sp["voice"], **kw).save(wav.replace(".wav", ".mp3"))

    last = None
    for i in range(retry + 1):
        try:
            asyncio.run(go(spec if i == 0 else voice_spec("_default")))
            raw = wav + ".trim.wav"
            _run([FF, "-y", "-hide_banner", "-loglevel", "error",
                            "-i", wav.replace(".wav", ".mp3"), "-af",
                            "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB,"
                            "areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB,"
                            "areverse",
                            "-ar", "32000", "-ac", "2", raw], check=True)
            loud_file(raw, wav)      # 句子级响度也走两遍口径，整集拼起来才不会忽大忽小
            os.path.exists(raw) and os.remove(raw)
            return dur_of(wav)
        except Exception as e:
            last = e
            time.sleep(1)
    raise RuntimeError("TTS 失败 " + text[:12] + " " + str(last))


SPEAK = re.compile(r"([\u4e00-\u9fa5A-Za-z0-9_]{1,6})[：:]")


def parse_line(line):
    """'顾北辰：A。 苏念念：B。' -> [(说话人, 台词)]；括号里的表演提示一律丢掉。"""
    s = re.sub(r"[（(][^）)]*[）)]", "", line or "").strip()
    if not s:
        return []
    ms = list(SPEAK.finditer(s))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(s)
        # 只削空白，句末的「。！？」要留给 H3——规范要求台词原样保留标点
        txt = s[m.end():end].strip(" \u3000")
        if txt:
            out.append((m.group(1), txt))
    return out or [("_default", s)]


def dub_track(line, total, out_wav):
    """按字数分配句内 slot，生成一条对白轨；没有台词返回 None。"""
    segs = parse_line(line)
    if not segs:
        return None
    tmp = tempfile.mkdtemp(prefix="vo_")
    items = []
    for i, (who, txt) in enumerate(segs):
        w = os.path.join(tmp, "l%d.wav" % i)
        clean = re.sub(r"[，。？！、,.?!…—\s“”\"'‘’]", "", txt)
        items.append((w, tts(txt, voice_spec(who), w), max(len(clean), 2)))
    # 先按原速排：语速不动，只把剩下的时间摊成句间留白；
    # 实在放不下才整体轻压缩，绝不为了填满镜头把一句话拖成 0.8× 的慢放。
    gap = 0.16
    tail = 0.18
    avail = max(total - 0.12 - tail, 0.6)
    natural = sum(d for _, d, _ in items) + gap * (len(items) - 1)
    if natural <= avail:
        slack = (avail - natural) * 0.8 / max(len(items) - 1, 1)
        gap = min(0.9, gap + slack)
        k = 1.0
    else:
        gap = 0.10
        need = sum(d for _, d, _ in items) + gap * (len(items) - 1)
        k = min(1.45, need / avail)
    filters, labels, delay = [], [], 0.10
    for i, (w, d, c) in enumerate(items):
        chain = ([("atempo=%.3f" % k)] if abs(k - 1.0) > 0.03 else []) + \
                ["adelay=%d|%d" % (int(delay * 1000), int(delay * 1000))]
        filters.append("[%d:a]" % i + ",".join(chain) + "[s%d]" % i)
        labels.append("[s%d]" % i)
        delay += (d / k) + gap
    filters.append("anullsrc=r=32000:cl=stereo,atrim=0:%.3f[base]" % total)
    filters.append("".join(labels) + "[base]amix=inputs=%d:normalize=0:dropout_transition=0,"
                   "atrim=0:%.3f,asetpts=PTS-STARTPTS[a]"
                   % (len(labels) + 1, total))
    mix = out_wav + ".mix.wav"
    _run([FF, "-y", "-hide_banner", "-loglevel", "error"] +
                   sum([["-i", w] for w, _, _ in items], []) +
                   ["-filter_complex", ";".join(filters), "-map", "[a]",
                    "-ar", "32000", "-ac", "2", mix], check=True)
    loud_file(mix, out_wav)      # 混音后再两遍对齐，整条对白轨响度一档到底
    os.path.exists(mix) and os.remove(mix)
    return out_wav


PIC_W, PIC_H = 720, 1280   # 成片统一画幅（竖屏 9:16）


def dims_of(path):
    r = subprocess.run([FF, "-hide_banner", "-i", path], capture_output=True, text=True, errors="replace",
                       creationflags=CNW)
    m = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})", r.stderr)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def norm_v(src, dst, total, dims=None):
    """统一画幅：等比铺满后居中裁切到 PIC_W×PIC_H；已是目标尺寸就纯拷贝不重编。"""
    w, h = dims or dims_of(src)
    if (w, h) == (PIC_W, PIC_H):
        _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
              "-map", "0:v", "-c:v", "copy", "-t", "%.3f" % total, dst], check=True)
    else:
        _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
              "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d"
              % (PIC_W, PIC_H, PIC_W, PIC_H),
              "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p",
              "-t", "%.3f" % total, dst], check=True)
    return dst


def voiced_of(src):
    """用 silencedetect 量一个镜头的总时长和"有声段"时长，用来算实际口播语速。"""
    r = subprocess.run([FF, "-hide_banner", "-i", src, "-af", "silencedetect=n=-32dB:d=0.15",
                        "-f", "null", "-"], capture_output=True, text=True, errors="ignore",
                       creationflags=CNW)
    t = r.stderr or ""
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", t)
    if not m:
        return 0.0, 0.0
    dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    sils = [(float(a), float(b)) for a, b in
            re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+)", t, re.S)]
    sil = sum(max(0, min(b, dur) - a) for a, b in sils)
    return dur, round(dur - sil, 2)


def speech_span(src):
    """用 20 ms RMS 包络量"真正在说话的那一段"：返回 (总时长, 首句起点, 末句终点)。
    原来的 voiced_of 用 -32 dB 阈值，房间底噪也高于它，整条都算"有声"，
    于是 5 秒长的一句被算成 5 秒"发声"，语速永远"看起来够了"，校准形同虚设。"""
    wav = src + ".tmp16k.wav"
    _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-vn",
          "-ac", "1", "-ar", "16000", wav], check=True)
    try:
        w = wave.open(wav, "rb")
        n = w.getnframes()
        data = array.array("h", w.readframes(n))
        w.close()
    finally:
        os.path.isfile(wav) and os.remove(wav)
    win, vals = 320, []          # 320 samples @16k = 20 ms
    for i in range(0, len(data) - win, win):
        chunk = data[i:i + win]
        e = sum(x * x for x in chunk) / win
        vals.append(10 * math.log10(e + 1e-9))
    if not vals:
        return 0.0, 0.0, 0.0
    p20 = statistics.quantiles(vals, n=5)[0]
    p90 = statistics.quantiles(vals, n=10)[8]
    th = max(p20 + 6.0, p90 - 14.0)       # 底噪 +6 dB 且不低于峰值下 14 dB
    idx = [i for i, x in enumerate(vals) if x > th]
    dur = len(vals) * 0.02
    if not idx:
        return dur, 0.0, 0.0
    return dur, idx[0] * 0.02, (idx[-1] + 1) * 0.02


def do_pace(p, ep, tier="preview", force=False):
    """语速校准：逐镜量真实口播跨度，低于目标就只对该镜音轨做 atempo（画面一帧不动），原片先备份。"""
    pc = pace_cfg()
    target = float(pc.get("line_cps", 6.0))
    cap = float(pc.get("tempo_cap", 1.45))
    folder = "预览" if tier == "preview" else "正式"
    # 备份必须按档位分开：预览档的 480×864 备份一旦被正式档当成"原片"，
    # 重编码后会把 768×1376 的正式片覆盖成预览尺寸。
    bak = pfile(p, "产出", "备份", "语速校准", tier, ep)
    os.makedirs(bak, exist_ok=True)
    rows = []
    for s in shots_of(p, ep):
        src = pfile(p, "产出", folder, ep, s["name"] + ".mp4")
        if not os.path.exists(src):
            continue
        vo_t = s.get("vo") if isinstance(s.get("vo"), str) else ""
        chars = sum(len(clean_line(t)) for _, t in parse_line(s.get("line") or vo_t or ""))
        if chars < 2:
            continue
        bakf = os.path.join(bak, s["name"] + "_orig.mp4")
        # 只认第一次的原始片：备份已存在就一律从备份量、从备份改。
        # 否则重跑会拿"已经 atempo 过"的音轨当原片，二次叠加直接飙到 8–10 字/秒。
        # 再加一道尺寸闸：备份分辨率与本档不一致（旧版没分档留下的）就不能用。
        if os.path.exists(bakf) and dims_of(bakf) != dims_of(src):
            log(p, f"{s['name']} 语速校准备份尺寸与本档不符，改用当前片当原片")
            bakf = ""
        base = bakf if (bakf and os.path.exists(bakf)) else src
        dur, t0, t1 = speech_span(base)
        span = t1 - t0
        if span <= 0.1:
            continue
        cps_now = chars / span
        cap_here = min(cap, 1.25) if chars <= 2 else cap   # 一两字的爆点句提速过头会糊字
        f = min(target / cps_now, cap_here)
        if f < 1.04:
            rows.append((s["name"], round(cps_now, 2), 1.0))
            continue
        if not os.path.exists(bakf):
            shutil.copy2(src, bakf)
        tmp = src + ".tmp.mp4"
        # 音画同步提速：只对音轨 atempo 会让"声音比口型快"，所以画面同倍 setpts 一起压。
        # 不补尾帧——补回原镜长会留下 1–2 秒定格，反而更假；镜头变短由拼片按实际时长重排。
        vf = "setpts=PTS/%.4f" % f
        _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", base,
              "-map", "0:v", "-map", "0:a",
              "-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
              "-pix_fmt", "yuv420p",
              "-af", "atempo=%.3f" % f, "-c:a", "aac", "-b:a", "128k",
              "-ar", "32000", "-ac", "2", "-shortest", tmp], check=True)
        if speech_span(tmp)[2] <= 0.05:
            log(p, f"{s['name']} 语速校准后音轨为空，回滚这一镜")
            os.path.isfile(tmp) and os.remove(tmp)
            continue
        os.replace(tmp, src)
        rows.append((s["name"], round(cps_now, 2), round(f, 2)))
        log(p, f"{s['name']} 语速 {cps_now:.2f} 字/秒 → atempo {f:.2f}（目标 {target:.1f}）")
    log(p, f"{ep} 语速校准：{len(rows)} 镜检查，"
           f"{sum(1 for r in rows if r[2] > 1)} 镜提速")
    return rows


def fix_audio(src, dst, total):
    """原生音轨模式：保留 H3 自己念的对白，只统一声道/采样率/响度，便于整集拼接。"""
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    w, h = dims_of(src)
    vf = [] if (w, h) == (PIC_W, PIC_H) else [
        "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d"
        % (PIC_W, PIC_H, PIC_W, PIC_H)]
    vcodec = ["-c:v", "copy"] if not vf else [
        "-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p"]
    st = loud_stats(src)
    _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
                    "-map", "0:v", "-map", "0:a?"] + vf + vcodec +
                    ["-af", "anull" if loud_ok(st) else loud_af(st),
                     "-c:a", "aac", "-b:a", "128k", "-ar", "32000", "-ac", "2",
                     "-t", "%.3f" % total, dst], check=True)
    return dst


def vo_shot(src, line, dst):
    """对白贴回镜头片段；同时丢掉 H3 自带的模型音轨（那玩意儿听着像外星语）。
    无台词的镜头也补一条静音轨——否则整集 concat 会因流布局不一致被截断。"""
    total = dur_of(src)
    tmp = tempfile.mkdtemp(prefix="vo_")
    trk = dub_track(line, total, os.path.join(tmp, "vo.wav"))
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    args = [FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src]
    if trk:
        args += ["-i", trk]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=32000:cl=stereo"]
    args += ["-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
             "-ar", "32000", "-t", "%.3f" % total, dst]
    _run(args, check=True)
    return dst


def do_vo(p, ep):
    ss = shots_of(p, ep)
    vodir = pfile(p, "产出", "配音", ep)
    os.makedirs(vodir, exist_ok=True)
    names, tier = [], "预览"
    for s in ss:
        src = pfile(p, "产出", "正式", ep, s["name"] + ".mp4")
        if os.path.exists(src):
            tier = "正式"
        else:
            src = pfile(p, "产出", "预览", ep, s["name"] + ".mp4")
        if not os.path.exists(src):
            log(p, s["name"] + " 无片，跳过配音")
            continue
        dst = os.path.join(vodir, s["name"] + ".mp4")
        try:
            if NATIVE_AUDIO:
                fix_audio(src, dst, dur_of(src))
            else:
                vo_shot(src, s.get("line", ""), dst)
            names.append(dst)
        except Exception as e:
            log(p, s["name"] + " 配音失败 " + str(e))
    if not names:
        return
    os.makedirs(pfile(p, "产出", "成片"), exist_ok=True)
    lst = os.path.join(vodir, "concat.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for x in names:
            f.write("file '" + x.replace("\\", "/") + "'\n")
    final = pfile(p, "产出", "成片", "%s_%s.mp4" % (ep, tier))
    cat = final + ".cat.mp4"
    _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", lst, "-c", "copy", cat], check=True)
    st = loud_stats(cat)          # 整集成片：按整条实测值一次推到 -16 LUFS（原先是单遍 -17）
    _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", cat,
                    "-c:v", "copy", "-af", "anull" if loud_ok(st) else loud_af(st),
                    "-c:a", "aac", "-b:a", "128k", "-ar", "32000",
                    "-movflags", "+faststart", final], check=True)
    if os.path.exists(cat):
        os.remove(cat)
    if tier == "正式":
        st = state_load(p)
        st["eps"][ep] = {"final": round(dur_of(final), 2), "at": time.strftime("%Y-%m-%d %H:%M:%S")}
        state_save(p, st)
    log(p, "%s %s成片 %.1fs（%d 镜带对白）" % (ep, tier, dur_of(final), len(names)))
    pack_ep(p, ep, final, tier)


def _sha1(fp):
    h = hashlib.sha1()
    with open(fp, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def _ts(t):
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return "%02d:%02d:%06.3f" % (h, m, s)


def _has_audio(fp):
    try:
        r = subprocess.run([FF, "-hide_banner", "-i", fp], capture_output=True, text=True,
                           encoding="utf-8", errors="ignore", creationflags=CNW)
        return "Audio:" in (r.stderr or "")
    except Exception:
        return False


def _stitch_sources(p, ep, tier_cn):
    """按首帧表顺序取该集要拼的逐镜视频：配音版优先，没有配音就退到原档。"""
    ss = shots_of(p, ep)
    dubs = pfile(p, "产出", "配音", ep)
    src = pfile(p, "产出", "预览" if tier_cn == "预览" else "正式", ep)
    names, missing = [], []
    for s in ss:
        cand = [os.path.join(dubs, s["name"] + ".mp4"), os.path.join(src, s["name"] + ".mp4")]
        f = next((x for x in cand if os.path.exists(x)), None)
        if f:
            names.append(f)
        else:
            missing.append(s["name"])
    return names, missing


def _concat_list(files, lst):
    with open(lst, "w", encoding="utf-8") as f:
        for x in files:
            f.write("file '" + os.path.abspath(x).replace("\\", "/") + "'\n")


def stitch_ep(p, ep, tier_cn):
    """一集拼合：逐镜 -> 一集。响度按整条实测一次推平，成功后出交付包。"""
    names, missing = _stitch_sources(p, ep, tier_cn)
    if not names:
        log(p, "%s 没有可拼的%s视频（预览/正式和配音都为空）" % (ep, tier_cn))
        return None
    if missing:
        log(p, "%s 有 %d 镜没有%s视频，先补镜：%s" % (ep, len(missing), tier_cn, "、".join(missing[:10])))
    outdir = pfile(p, "产出", "成片")
    os.makedirs(outdir, exist_ok=True)
    lst = os.path.join(outdir, "_拼合_%s_%s.txt" % (ep, tier_cn))
    _concat_list(names, lst)
    final = os.path.join(outdir, "%s_%s.mp4" % (ep, tier_cn))
    cat = final + ".cat.mp4"
    _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
          "-i", lst, "-c", "copy", cat], check=True)
    try:
        if _has_audio(cat):
            st = loud_stats(cat)
            _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", cat, "-c:v", "copy",
                  "-af", "anull" if loud_ok(st) else loud_af(st),
                  "-c:a", "aac", "-b:a", "128k", "-ar", "32000",
                  "-movflags", "+faststart", final], check=True)
        else:
            _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", cat, "-c", "copy",
                  "-movflags", "+faststart", final], check=True)
    finally:
        if os.path.exists(cat):
            os.remove(cat)
    if os.path.exists(lst):
        os.remove(lst)
    sec = round(dur_of(final), 2)
    # 每集也落一份 json：和全剧那份同构，前端、交付包、事后核对都靠它，不靠现场算时长
    ep_meta = {"project": p, "ep": ep, "tier": tier_cn, "shots": len(names),
               "missing": missing, "seconds": sec, "size": os.path.getsize(final),
               "created": time.strftime("%Y-%m-%d %H:%M:%S")}
    json.dump(ep_meta, open(os.path.join(outdir, "%s_%s.json" % (ep, tier_cn)), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    if tier_cn == "正式":
        st = state_load(p)
        st.setdefault("eps", {})[ep] = {"final": sec,
                                        "at": ep_meta["created"]}
        state_save(p, st)
    log(p, "%s %s拼合完成 %.1fs / %d 镜 -> 成片/%s" % (ep, tier_cn, sec, len(names),
                                                    os.path.basename(final)))
    try:
        pack_ep(p, ep, final, tier_cn)
    except Exception as e:
        log(p, "%s 交付包生成失败（成片本身已出）：%s" % (ep, e))
    return final


def _is_trailer(p, ep):
    fp = pfile(p, "镜头", "首帧表_%s.json" % ep)
    if not os.path.exists(fp):
        return False
    try:
        d = json.load(open(fp, encoding="utf-8"))
    except Exception:
        return False
    return "预告" in (d.get("note") or "") or "trailer" in str(d.get("version") or "")


def stitch_all(p, tier_cn):
    """全剧拼合：先查每一集的分集成片是否都在，全在才拼成一整片。"""
    outdir = pfile(p, "产出", "成片")
    eps = all_eps(p)
    main_eps = [e for e in eps if not _is_trailer(p, e)]
    trailers = [e for e in eps if _is_trailer(p, e)]
    have, missing = [], []
    for e in main_eps:
        fp = os.path.join(outdir, "%s_%s.mp4" % (e, tier_cn))
        (have if os.path.exists(fp) and os.path.getsize(fp) > 10000 else missing).append(e)
    if missing:
        log(p, "全剧%s拼合未开始：%d/%d 集已就绪，缺 %s"
            % (tier_cn, len(have), len(main_eps), "、".join(missing)))
        return {"ok": False, "have": have, "missing": missing, "trailers": trailers}
    files = [os.path.join(outdir, "%s_%s.mp4" % (e, tier_cn)) for e in main_eps]
    lst = os.path.join(outdir, "_拼合_全剧_%s.txt" % tier_cn)
    _concat_list(files, lst)
    final = os.path.join(outdir, "全剧_%s.mp4" % tier_cn)
    cat = final + ".cat.mp4"
    _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
          "-i", lst, "-c", "copy", cat], check=True)
    try:
        if _has_audio(cat):
            st = loud_stats(cat)
            _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", cat, "-c:v", "copy",
                  "-af", "anull" if loud_ok(st) else loud_af(st),
                  "-c:a", "aac", "-b:a", "128k", "-ar", "32000",
                  "-movflags", "+faststart", final], check=True)
        else:
            _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", cat, "-c", "copy",
                  "-movflags", "+faststart", final], check=True)
    finally:
        if os.path.exists(cat):
            os.remove(cat)
    if os.path.exists(lst):
        os.remove(lst)
    total = dur_of(final)
    meta = {"project": p, "tier": tier_cn, "episodes": main_eps,
            "trailers_skipped": trailers,
            "ep_count": len(main_eps),
            "seconds": round(total, 2), "size": os.path.getsize(final),
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "eps_detail": [{"ep": e,
                            "seconds": round(dur_of(os.path.join(outdir, "%s_%s.mp4" % (e, tier_cn))), 2)}
                           for e in main_eps],
            "note": "预告片不计入正片整片" if trailers else ""}
    json.dump(meta, open(os.path.join(outdir, "全剧_%s.json" % tier_cn), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    log(p, "全剧%s拼合完成：%d 集 / %.1f 分钟 -> 成片/全剧_%s.mp4"
        % (tier_cn, len(main_eps), total / 60, tier_cn))
    return {"ok": True, "file": final, "seconds": round(total, 2), "episodes": main_eps}


def stitch_state(p):
    """给前端的一次性检查：每集和全剧是否可拼。"""
    outdir = pfile(p, "产出", "成片")
    eps = all_eps(p)
    rows = []
    for e in eps:
        pv = os.path.join(outdir, "%s_预览.mp4" % e)
        fn = os.path.join(outdir, "%s_正式.mp4" % e)
        rows.append({"ep": e,
                     "trailer": _is_trailer(p, e),
                     "preview": os.path.exists(pv) and os.path.getsize(pv) > 10000,
                     "final": os.path.exists(fn) and os.path.getsize(fn) > 10000,
                     "preview_sec": round(dur_of(pv), 1) if os.path.exists(pv) else 0,
                     "final_sec": round(dur_of(fn), 1) if os.path.exists(fn) else 0})
    main = [r for r in rows if not r["trailer"]]
    all_p = os.path.join(outdir, "全剧_预览.mp4")
    all_f = os.path.join(outdir, "全剧_正式.mp4")
    return {"ok": True,
            "eps": rows,
            "main_total": len(main),
            "preview_ready": sum(1 for r in main if r["preview"]),
            "final_ready": sum(1 for r in main if r["final"]),
            "missing_preview": [r["ep"] for r in main if not r["preview"]],
            "missing_final": [r["ep"] for r in main if not r["final"]],
            "film_preview": all_p if os.path.exists(all_p) else "",
            "film_final": all_f if os.path.exists(all_f) else "",
            "film_preview_sec": round(dur_of(all_p), 1) if os.path.exists(all_p) else 0,
            "film_final_sec": round(dur_of(all_f), 1) if os.path.exists(all_f) else 0}


def pack_ep(p, ep, final, tier):
    """交付包：成片 + srt 字幕 + manifest（镜头清单/时长/指纹）+ 人读的素材清单。
    台词时间先用首帧表按字数均分，若有 ASR 转写（状态/asr_<EP>.json）则改用实测时间。"""
    ss = shots_of(p, ep)
    vodir = pfile(p, "产出", "配音", ep)
    out = pfile(p, "产出", "交付", ep)
    os.makedirs(out, exist_ok=True)
    asr = {}
    afp = pfile(p, "状态", "asr_%s.json" % ep)
    if os.path.exists(afp):
        for it in json.load(open(afp, encoding="utf-8")).get("items", []):
            asr.setdefault(it["shot"], []).append(it)
    clean = lambda t: re.sub(r"[，。？！、,.?!…—\s“”\"'‘’]", "", t)
    rows, srt, offset, idx = [], [], 0.0, 1
    for s in ss:
        f = os.path.join(vodir, s["name"] + ".mp4")
        if not os.path.exists(f):
            continue
        d = dur_of(f)
        vo_t = s.get("vo") if isinstance(s.get("vo"), str) else ""
        segs = parse_line(s.get("line") or vo_t or "")
        if asr.get(s["name"]):
            got = asr[s["name"]]                      # ASR 只借时间轴，字幕文字一律用首帧表的正式台词
            srt.append((idx, offset + got[0]["start"],
                        min(offset + got[-1]["end"], offset + d),
                        "".join(t for _, t in segs).strip())); idx += 1
        elif segs:
            chars = sum(max(len(clean(t)), 1) for _, t in segs)
            cur, span = offset + 0.10, max(d - 0.20, 0.5)
            for _, txt in segs:
                share = max(len(clean(txt)), 1) / chars
                srt.append((idx, cur, cur + span * share, txt)); idx += 1
                cur += span * share
        rows.append({"shot": s["name"], "file": os.path.relpath(f, pfile(p, "产出")).replace("\\", "/"),
                     "sec": round(d, 2), "len": s["len"], "line": s.get("line", ""),
                     "sha1": _sha1(f), "first_frame": _sha1(pfile(p, "镜头", "首帧", "首帧_%s.png" % s["name"]))
                     if os.path.exists(pfile(p, "镜头", "首帧", "首帧_%s.png" % s["name"])) else ""})
        offset += d
    srt_fp = os.path.join(out, "%s_字幕.srt" % ep)
    with open(srt_fp, "w", encoding="utf-8") as f:
        for i, a, b, txt in srt:
            f.write("%d\n%s --> %s\n%s\n\n" % (i, _ts(a), _ts(b), txt))
    g = _gate_tuple(p, ep)
    man = {
        "project": p, "ep": ep, "tier": tier,
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "video": {"file": os.path.basename(final), "sec": round(dur_of(final), 2),
                  "size": os.path.getsize(final) if os.path.exists(final) else 0,
                  "sha1": _sha1(final) if os.path.exists(final) else ""},
        "subtitle": os.path.basename(srt_fp), "subtitle_cues": len(srt),
        "audio": CFG.get("audio", "tts"),
        "recipe": {k: {"steps": v.get("steps"), "size": "%sx%s" % (v.get("width"), v.get("height"),
                    ), "unet": v.get("unet"), "lora": v.get("lora")} for k, v in CFG["recipes"].items()},
        "speakers": {k: v.get("id") for k, v in (CFG.get("speakers") or {}).items()},
        "gate": {"ok": g[0], "accepted": g[1], "need": g[2], "rejected": g[3]},
        "shots": rows,
    }
    json.dump(man, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    with open(os.path.join(out, "素材清单.md"), "w", encoding="utf-8") as f:
        f.write("# %s 交付清单（%s档）\n\n" % (ep, tier))
        f.write("- 成片：`%s` %.2fs\n- 字幕：`%s`（%d 条）\n- 字幕时间：%s\n\n"
                % (os.path.basename(final), dur_of(final), os.path.basename(srt_fp), len(srt),
                   "ASR 实测" if asr else "按台词字数估算"))
        f.write("| 镜 | 秒 | 台词 | 指纹 |\n|---|---|---|---|\n")
        for r in rows:
            f.write("| %s | %.2f | %s | %s |\n" % (r["shot"], r["sec"], (r["line"] or "—")[:28], r["sha1"]))
    log(p, "%s 交付包 %d 镜 / %d 条字幕 -> 产出/交付/%s" % (ep, len(rows), len(srt), ep))


def _gate_tuple(p, ep):
    fp = pfile(p, "状态", "review.json")
    rv = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {}
    ss = shots_of(p, ep)
    acc = sum(1 for s in ss if rv.get(s["name"], {}).get("state") == "accepted")
    rej = [s["name"] for s in ss if rv.get(s["name"], {}).get("state") == "rejected"]
    ratio = float(CFG.get("gate", {}).get("final_accept_ratio", 0.8))
    need = int(-(-len(ss) * ratio // 1)) if ss else 0
    return (bool(ss) and acc >= need and not rej, acc, need, rej)


def do_dub(p, ep):
    """不重跑画面，只把已经渲好的片段重新贴一遍对白（换音色/改台词后秒级生效）。
    原生音轨模式下画面自带语音，重贴对白会覆盖掉，所以直接拒绝。"""
    if NATIVE_AUDIO:
        log(p, "当前是原生音轨模式（audio=native），重贴对白会把模型自己念的台词盖掉；要改就改台词重渲")
        return
    ss = shots_of(p, ep)
    n = 0
    for s in ss:
        for mode, folder in (("preview", "预览"), ("final", "正式")):
            src = pfile(p, "产出", folder, ep, s["name"] + ".mp4")
            if not os.path.exists(src):
                continue
            tmp = src + ".dub.mp4"
            try:
                vo_shot(src, s.get("line", ""), tmp)
                os.replace(tmp, src)
                n += 1
            except Exception as e:
                log(p, s["name"] + " " + mode + " 重贴失败 " + str(e))
                if os.path.exists(tmp):
                    os.remove(tmp)
    log(p, ep + " 重贴对白 " + str(n) + " 个片段")


def _burn_srt(p, ep, srt):
    """ASR 有细分时间轴：烧录用它，一句一条，避免按宽度硬折行把词拆开。"""
    afp = pfile(p, "状态", "asr_%s.json" % ep)
    if not os.path.exists(afp):
        return srt
    a = json.load(open(afp, encoding="utf-8"))
    items = a.get("items") or []
    if not items:
        return srt
    ss = shots_of(p, ep)
    vodir = pfile(p, "产出", "配音", ep)
    offs, t = {}, 0.0
    for s in ss:
        offs[s["name"]] = t
        f = os.path.join(vodir, s["name"] + ".mp4")
        t += dur_of(f) if os.path.exists(f) else s["len"] / 24.0
    out = os.path.join(os.path.dirname(srt), "_烧录.srt")
    with open(out, "w", encoding="utf-8") as f:
        for i, it in enumerate(items, 1):
            base = offs.get(it["shot"], 0.0)
            f.write("%d\n%s --> %s\n%s\n\n" % (i, _ts(base + it["start"]), _ts(base + it["end"]), it["text"]))
    return out


def _sub_style(h):
    """SRT 交给 libass 时默认 PlayResY=288，force_style 里的字号/描边/底距会被 h/288 倍放大
    （720x1280 就是 4.44 倍，FontSize=19 会渲成 85px 的巨字幕）。这里按成片高度反算成 PlayRes
    单位，保证无论出 480p 还是 1080p，字高都≈画面高 3%、底距≈8.5%。"""
    h = h or 1280
    k = 288.0 / h
    fs = round(h * 0.032 * k, 1)    # 字高 3.2% 画面高（720x1280 约 41px，抖音竖屏常规）
    ol = round(h * 0.0030 * k, 1)   # 描边约 0.3% 画面高
    sh = round(h * 0.0018 * k, 1)   # 阴影
    mv = int(round(h * 0.085 * k))  # 底距 8.5% 画面高
    return ("FontName=Microsoft YaHei,FontSize=%s,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00101010,BorderStyle=1,Outline=%s,Shadow=%s,MarginV=%d,"
            "Alignment=2,Bold=1" % (fs, ol, sh, max(6, mv)))


def do_burn(p, ep, tier=None):
    """把交付 srt 烧进画面，产出可直接发布的硬字幕版（疑留 srt 供平台再挂）。"""
    srt = pfile(p, "产出", "交付", ep, "%s_字幕.srt" % ep)
    if not os.path.exists(srt):
        log(p, f"{ep} 还没有交付字幕，先跑 pack")
        return
    baked = json.load(open(pfile(p, "状态", "baked_%s.json" % ep), encoding="utf-8")) \
        if os.path.exists(pfile(p, "状态", "baked_%s.json" % ep)) else None
    if baked is None:
        log(p, f"{ep} 还没有做过自带字幕检测（baked_{ep}.json 不存在），无法确认画面是否干净，已跳过烧录")
        return
    if baked.get("errors") and not baked.get("baked"):
        log(p, f"{ep} 自带字幕检测不可用（OCR 失败 {baked['errors']} 次，需云端凭证），"
               f"无法确认画面是否干净，已跳过烧录")
        return
    if baked.get("baked"):
        names = "、".join(b["shot"] for b in baked["baked"])
        log(p, f"{ep} 有 {len(baked['baked'])} 镜画面自带字幕（{names}），烧硬字幕会双行，已跳过；"
               f"要么退回重渲这几镜，要么交付 srt 让平台挂")
        return
    srt = _burn_srt(p, ep, srt)
    if not tier:
        tier = "正式" if os.path.exists(pfile(p, "产出", "成片", "%s_正式.mp4" % ep)) else "预览"
    src = pfile(p, "产出", "成片", "%s_%s.mp4" % (ep, tier))
    if not os.path.exists(src):
        log(p, f"{ep} 没有 {tier} 成片")
        return
    out = pfile(p, "产出", "成片", "%s_%s_字幕版.mp4" % (ep, tier))
    style = _sub_style(probe_av(src).get("h"))
    r = _run([FF, "-y", "-hide_banner", "-loglevel", "error", "-i", src,
                        "-vf", "subtitles=%s:force_style='%s'" % (os.path.basename(srt), style),
                        "-c:v", "libx264", "-crf", "19", "-preset", "medium",
                        "-c:a", "copy", "-movflags", "+faststart", out],
                       cwd=os.path.dirname(srt), capture_output=True,
                       encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        log(p, f"{ep} 烧字幕失败 " + (r.stderr or "")[-200:])
        return
    log(p, f"{ep} 硬字幕版 {tier} {dur_of(out):.1f}s -> 成片/{os.path.basename(out)}")


def probe_av(path):
    """读尺寸/帧率/时长/是否有音轨（ffmpeg 的 stderr 里就有）。"""
    r = _run([FF, "-hide_banner", "-i", path], capture_output=True, encoding="utf-8", errors="ignore")
    t = r.stderr or ""
    w = h = 0
    m = re.search(r"Video:.*?, (\d{2,5})x(\d{2,5})", t)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
    fps = 0.0
    m = re.search(r"([\d.]+) fps", t)
    if m:
        try:
            fps = float(m.group(1))
        except Exception:
            fps = 0.0
    dur = 0.0
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", t)
    if m:
        dur = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    return {"w": w, "h": h, "fps": round(fps, 2), "sec": round(dur, 3), "audio": "Audio:" in t}


def _qc_item(name, source, state, value, note=""):
    return {"name": name, "source": source, "state": state, "value": value, "note": note}


def do_qc(p, ep):
    """质检矩阵：自动项能算的都算（规格/时长/响度/静音比/抖动/音轨），
    人工项（身份一致、口型对位）默认 pending —— 缺项就是"没检"，绝不冒充通过。
    同时抽 15%/50%/85% 三帧存盘供人核对，最后出一份人读的 Markdown 报告。"""
    import numpy as np
    ss = shots_of(p, ep)
    qdir = pfile(p, "产出", "质检", "帧", ep)
    os.makedirs(qdir, exist_ok=True)
    rv = {}
    try:
        rv = json.load(open(pfile(p, "状态", "review.json"), encoding="utf-8"))
    except Exception:
        rv = {}
    rows = []
    for s in ss:
        fin = pfile(p, "产出", "正式", ep, s["name"] + ".mp4")
        v = fin if os.path.exists(fin) else pfile(p, "产出", "预览", ep, s["name"] + ".mp4")
        if not os.path.exists(v):
            continue
        mode = "final" if v == fin else "preview"
        pr = probe_av(v)
        st = loud_stats(v)
        dur, voice = voiced_of(v)
        sil = round(max(0.0, (dur - voice) / dur), 3) if dur > 0 else 0.0
        has_line = bool(clean_line(s.get("line", "")))

        # 抖动（原有口径，保留 jit）
        raw = _run([FF, "-hide_banner", "-loglevel", "error", "-i", v, "-vf", "scale=160:-2",
                              "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
        frames = len(raw) // (160 * 284)
        a = np.frombuffer(raw[:frames * 160 * 284], dtype=np.uint8).reshape(frames, 284, 160).astype(np.float32)
        d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2)) if frames > 1 else np.array([0])

        # 抽 3 帧存盘（给人工核对身份/口型用）
        for frac in (0.15, 0.5, 0.85):
            jpg = os.path.join(qdir, "%s_p%d.jpg" % (s["name"], int(frac * 100)))
            try:
                _run([FF, "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.2f" % (max(dur, 0.1) * frac),
                      "-i", v, "-frames:v", "1", "-vf", "scale=-2:640", jpg], timeout=30)
            except Exception:
                pass

        items = []
        # 规格：只看"够不够看"的低限（≥480×864）。为什么不用 720 卡：产出/正式 目录里本来就混着
        # multi(608×1088) / link(480×864) / 旧 Pika6 的片子，它们的严格下限不是 720——那是"档位"问题，
        # 用 info 说明，不判 fail（否则整集满屏红，真缺陷反而被淹掉）。
        if pr["w"] and pr["h"]:
            ok = pr["w"] >= 480 and pr["h"] >= 864
            items.append(_qc_item("规格", "auto", "pass" if ok else "fail",
                                  "%dx%d/%.2ffps" % (pr["w"], pr["h"], pr["fps"]),
                                  "" if ok else "低于 480×864，手机上看不清"))
        else:
            items.append(_qc_item("规格", "auto", "pending", "", "读不到视频规格"))
        if mode == "final" and pr["w"] and pr["w"] < 720:
            items.append(_qc_item("档位", "info", "info", "非 piH3 final",
                                  "%dx%d：multi/link/旧口径产物，要 720p 需重跑正式档" % (pr["w"], pr["h"])))
        elif mode == "preview":
            items.append(_qc_item("档位", "info", "info", "预览", "预览档合格即可，正式档另跑"))
        # 时长与首帧表一致：允许 do_pace 的 ×1.45 语速压缩把镜头缩短
        want = round(s["len"] / 24.0, 2)
        lo, hi = want / 1.45 - 0.15, want + 0.6
        okdur = lo <= pr["sec"] <= hi
        items.append(_qc_item("时长", "auto", "pass" if okdur else "fail",
                              "%.2fs / 表 %.2fs" % (pr["sec"], want),
                              "" if okdur else "与首帧表差 %.2fs（超出语速压缩允许区间）" % abs(pr["sec"] - want)))
        # 音轨
        items.append(_qc_item("音轨", "auto", "pass" if pr["audio"] else "fail",
                              "有" if pr["audio"] else "无",
                              "" if pr["audio"] else "整片会因流布局不一致被截断"))
        # 逐镜响度只作参考（H3 原生音轨本身就忽大忽小，统一响度在拼整集时做）
        if st:
            items.append(_qc_item("响度", "info", "info",
                                  "%.1f LUFS / TP %.1f" % (st["input_i"], st["input_tp"]),
                                  "整集统一到 %.0f LUFS 在成片那一步做" % LOUD_I))
        else:
            items.append(_qc_item("响度", "info", "info", "", "测量失败"))
        # 静音比（有台词镜才有意义）
        if has_line and pr["audio"]:
            items.append(_qc_item("静音比", "auto", "pass" if sil <= 0.85 else "fail",
                                  "%.0f%%" % (sil * 100), "" if sil <= 0.85 else "空镜感偏重"))
        # 抖动：用 p95 而不是 max，单帧切点尖峰不该让整镜判死
        d2 = d[1:] if len(d) > 1 else d
        jm = round(float(d2.mean()), 2)
        jx = round(float(np.percentile(d2, 95)), 2)
        jt = "pass" if jx <= 25 else ("fail" if jx > 38 else "pending")
        items.append(_qc_item("抖动", "auto", jt, "mean %.1f / p95 %.1f" % (jm, jx),
                              "" if jt == "pass" else "帧间跳变偏大，可能闪帧"))
        # 人工项：审片结论当作身份一致的输入；没审就是 pending
        rvs = (rv.get(s["name"]) or {}).get("state")
        items.append(_qc_item("身份一致", "manual",
                              "pass" if rvs == "accepted" else ("fail" if rvs == "rejected" else "pending"),
                              {"accepted": "已通过", "rejected": "已打回"}.get(rvs, "未审片"),
                              "" if rvs else "看 产出/质检/帧/%s/ 的抽帧核对脸和服装" % ep))
        items.append(_qc_item("口型对位", "manual", "pending", "未检", "看片确认口播与口型"))

        rows.append({"shot": s["name"], "mode": mode, "sec": pr["sec"], "frames": frames, "want_sec": want,
                     "line": bool(has_line), "jit_mean": jm, "jit_p95": jx, "silence": sil,
                     "loud_i": (st or {}).get("input_i"), "loud_tp": (st or {}).get("input_tp"),
                     "w": pr["w"], "h": pr["h"], "fps": pr["fps"], "audio": pr["audio"],
                     "state": ("fail" if any(i["state"] == "fail" for i in items)
                               else ("pending" if any(i["state"] == "pending" for i in items) else "pass")),
                     "items": items})

    film = pfile(p, "产出", "成片", "%s_正式.mp4" % ep)
    if not os.path.exists(film):
        film = pfile(p, "产出", "成片", "%s_预览.mp4" % ep)
    asrf = pfile(p, "状态", "asr_%s.json" % ep)
    asr = None
    try:
        # ASR 一次要跑一两分钟，成片没变就直接复用上次结果
        if os.path.exists(asrf) and os.path.getmtime(asrf) >= os.path.getmtime(film):
            asr = json.load(open(asrf, encoding="utf-8"))
    except Exception:
        asr = None
    if not asr:
        asr = asr_check(p, ep)
    if asr:
        for r in rows:
            hit = asr["by_shot"].get(r["shot"])
            if hit:
                r["asr"] = hit["text"]
                r["asr_ratio"] = hit["ratio"]
                r["asr_ok"] = hit["ok"]
                r["items"].append(_qc_item("台词识别", "auto", "pass" if hit["ok"] else "fail",
                                           "吻合 %.0f%%" % (hit["ratio"] * 100),
                                           "" if hit["ok"] else "与首帧表台词差距大"))
    bfp = pfile(p, "状态", "baked_%s.json" % ep)
    baked = None
    try:
        if os.path.exists(bfp) and os.path.getmtime(bfp) >= os.path.getmtime(film):
            baked = json.load(open(bfp, encoding="utf-8"))
    except Exception:
        baked = None
    if baked is None:
        baked = baked_text_check(p, ep, ss)
        if not (baked.get("errors") and not baked.get("baked")):
            try:
                json.dump(baked, open(bfp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            except Exception:
                pass
    usable = bool(baked) and not (baked.get("errors") and not baked.get("baked"))
    bset = {b["shot"]: b["text"] for b in baked.get("baked", [])} if usable else {}
    for r in rows:
        if r["shot"] in bset:
            r["baked"] = bset[r["shot"]]
            r["items"].append(_qc_item("画面自带字", "auto", "fail", "、".join(bset[r["shot"]][:3]),
                                       "H3 把台词画进画面了，烧字幕会双行"))

    # 整集项：交付物是拼好的成片，响度/规格/开头结尾按成片判；逐镜响度只用来查"接缝跳变"
    ep_items = []
    if os.path.exists(film):
        fpr = probe_av(film)
        fst = loud_stats(film)
        if fst:
            ep_items.append(_qc_item("成片响度", "auto", "pass" if loud_ok(fst) else "fail",
                                     "%.1f LUFS / TP %.1f" % (fst["input_i"], fst["input_tp"]),
                                     "" if loud_ok(fst) else "目标 %.0f LUFS / TP ≤%.1f" % (LOUD_I, LOUD_TP)))
        else:
            ep_items.append(_qc_item("成片响度", "auto", "pending", "", "测量失败"))
        ep_items.append(_qc_item("成片规格", "auto",
                                 "pass" if fpr["w"] >= 720 and fpr["h"] >= 1280 else "pending",
                                 "%dx%d/%.2ffps" % (fpr["w"], fpr["h"], fpr["fps"]),
                                 "" if fpr["w"] >= 720 else "720×1280 需正式档整集"))
        wantsum = round(sum(r["want_sec"] for r in rows), 2)
        actual = round(sum(r["sec"] for r in rows), 2)
        dv = abs(fpr["sec"] - actual)
        note = ""
        if dv > 1.0:
            note = "拼装丢帧 %.1fs" % dv
        if fpr["sec"] - wantsum > 1.5:
            note = (note + "；" if note else "") + "比首帧表长 %.1fs（每镜尾部余量累计）" % (fpr["sec"] - wantsum)
        ep_items.append(_qc_item("成片时长", "auto", "pass" if dv <= 1.0 else "fail",
                                 "%.1fs / 镜和 %.1fs" % (fpr["sec"], actual), note))
    else:
        ep_items.append(_qc_item("成片", "auto", "pending", "", "还没拼成片"))

    # 接缝响度：只比较"前后两镜都有台词"的接缝。空镜（纯环境声）本来就轻，不算缺陷，
    # 但两段都有人的对话忽大忽小，整集统一增益下照样会"啪"一下，那是 H3 音轨的真缺陷。
    jumps = []
    for a1, b1 in zip(rows, rows[1:]):
        if a1.get("line") and b1.get("line") and a1.get("loud_i") is not None and b1.get("loud_i") is not None:
            gap = abs(a1["loud_i"] - b1["loud_i"])
            if gap > 12:
                jumps.append({"a": a1["shot"], "b": b1["shot"], "gap": round(gap, 1)})
    ep_items.append(_qc_item("接缝响度", "auto", "pass" if not jumps else "fail",
                             "%d 处跳变" % len(jumps) if jumps else "无",
                             "" if not jumps else "；".join("%s→%s %.0fdB" % (j["a"][-3:], j["b"][-3:], j["gap"]) for j in jumps)))
    if asr:
        s2 = asr.get("summary") or {}
        pass_ratio = (s2.get("ok", 0) / s2["checked"]) if s2.get("checked") else None
        ep_items.append(_qc_item("台词还原", "auto",
                                 "pass" if pass_ratio is not None and pass_ratio >= 0.8 else
                                 ("pending" if pass_ratio is None else "fail"),
                                 "%d/%d 镜吻合" % (s2.get("ok", 0), s2.get("checked", 0)),
                                 "" if pass_ratio is not None and pass_ratio >= 0.8 else "低于 80% 或被漏检"))
    ep_items.append(_qc_item("硬字幕可用", "auto", "fail" if bset else ("pending" if not usable else "pass"),
                             ("%d 镜画面自带字" % len(bset)) if bset else ("已检查" if usable else "未检查"),
                             "先无硬字幕版 + srt" if (bset or not usable) else ""))

    auto_pass = sum(1 for r in rows if r["state"] == "pass")
    auto_fail = sum(1 for r in rows if r["state"] == "fail")
    pending = sum(1 for r in rows if r["state"] == "pending")
    nofail = len(rows) - auto_fail
    summary = {"total": len(rows), "pass": auto_pass, "fail": auto_fail, "no_fail": nofail,
               "pending": pending, "loud_jumps": jumps,
               "ep_fail": sum(1 for i in ep_items if i["state"] == "fail"),
               "ep_pending": sum(1 for i in ep_items if i["state"] == "pending"),
               "asr": (asr or {}).get("summary", {}), "baked": len(bset)}

    out = pfile(p, "产出", "质检", f"{ep}.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    data = {"ep": ep, "audio": CFG.get("audio", "tts"), "target": {"lufs": LOUD_I, "tp": LOUD_TP},
            "summary": summary,
            "asr": (asr or {}).get("summary", {}),
            "baked": {"count": len(bset), "shots": sorted(bset.keys()),
                      "unknown": not usable, "errors": (baked or {}).get("errors", 0)},
            "frames_dir": os.path.relpath(qdir, pfile(p, "产出")).replace("\\", "/"),
            "ep_items": ep_items,
            "shots": rows}
    json.dump(data, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # Markdown 报告：逐镜一行台账，人工项显式写"未检"，不把没检的说成通过
    md = pfile(p, "产出", "质检", f"{ep}.md")
    lines = ["# %s 质检报告" % ep, "",
             "- 生成时间：%s" % time.strftime("%Y-%m-%d %H:%M:%S"),
             "- 口径：成片 %.0f LUFS / TP ≤%.1f；镜时长按首帧表，允许 ×1.45 语速压缩（下限表长/1.45−0.15s）；抖动 p95 ≤25；接缝响度 ≤12 dB" % (LOUD_I, LOUD_TP),
             "- 逐镜：自动项零失败 %d 镜；不通过 %d / 未检 %d（共 %d 镜）" % (nofail, auto_fail, pending, len(rows)),
             "- 整集：不通过 %d / 未检 %d" % (summary["ep_fail"], summary["ep_pending"]),
             "- 抽帧：产出/质检/帧/%s/（每镜 15%%、50%%、85%% 三张）" % ep,
             "", "## 整集", "", "| 项 | 判 | 实测 | 备注 |", "|---|---|---|---|"]
    for i in ep_items:
        lines.append("| %s | %s | %s | %s |" % (i["name"], i["state"], i["value"], i["note"]))
    lines += ["", "## 逐镜", "", "| 镜 | 时长 | 判 | 响度 | 台词 | 问题/未检 |", "|---|---|---|---|---|---|"]
    for r in rows:
        asr_txt = ("%.0f%%" % (r["asr_ratio"] * 100)) if r.get("asr_ratio") is not None else "—"
        bad = "；".join("%s %s" % (i["name"], i["note"] or i["value"])
                        for i in r["items"] if i["state"] in ("fail", "pending"))
        loud_txt = ("%.1f" % r["loud_i"]) if r.get("loud_i") is not None else "—"
        lines.append("| %s | %.2fs | %s | %s | %s | %s |"
                     % (r["shot"], r["sec"], r["state"], loud_txt, asr_txt, bad[:110] or "—"))
    lines += ["", "## 待人工（缺项就是没检，不是通过）", ""]
    for r in rows:
        miss = [i["name"] for i in r["items"] if i["state"] == "pending"]
        if miss:
            lines.append("- %s：%s" % (r["shot"], "、".join(miss)))
    open(md, "w", encoding="utf-8").write("\n".join(lines) + "\n")

    log(p, f"{ep} 质检 {len(rows)} 镜：通过 {auto_pass} / 不通过 {auto_fail} / 未检 {pending}"
           + "；整集不通过 %d" % summary["ep_fail"]
           + ("；接缝跳变 %d 处" % len(jumps) if jumps else "")
           + ("；台词" + json.dumps((asr or {}).get("summary", {}), ensure_ascii=False) if asr else ""))
    return summary


def _find_mk():
    p = shutil.which("mediakit-cli")
    if p:
        return p
    # 控制台作业里常常没有 PATH，退到沙箱 dlcs 目录里找
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Doubao", "User Data", "Default", "sandbox_envs_dir", "envs")
    try:
        for d in sorted(os.listdir(root), key=lambda x: -os.path.getmtime(os.path.join(root, x))):
            exe = os.path.join(root, d, "override_dlcs", "mediakit-cli.exe")
            if os.path.exists(exe):
                return exe
    except Exception:
        pass
    return "mediakit-cli"


MK_CLI = _find_mk()


MK_ERR = {"last": ""}


def _mk(args, timeout=600, tries=2):
    """调 mediakit-cli，返回解析后的 JSON；失败重试一次，仍失败返回 None（不阻塞主流程）。
    从控制台拉起的作业可能没有 PATH，所以第一个参数按绝对路径兜底。"""
    if args and args[0] == "mediakit-cli":
        args = [MK_CLI] + list(args[1:])
    for i in range(max(1, tries)):
        try:
            r = _run(args, capture_output=True, encoding="utf-8", errors="ignore", timeout=timeout)
            if r.returncode == 0:
                return json.loads((r.stdout or "").strip() or "{}")
            MK_ERR["last"] = "rc=%s %s" % (r.returncode, ((r.stderr or "") + (r.stdout or ""))[:300])
        except Exception as e:
            MK_ERR["last"] = repr(e)[:300]
        if i + 1 < tries:
            time.sleep(0.8)
    return None


def baked_text_check(p, ep, shots, tier="正式", ratio=0.6):
    """逐镜抽 3 帧做 OCR，判断 H3 有没有把台词画进画面。
    命中就记 baked_text，烧硬字幕前先看它，避免观众看到两行字。"""
    import tempfile
    d = TIER_DIR.get("final" if tier == "正式" else tier, "预览")
    hits, rows = [], []
    tmpd = tempfile.mkdtemp(prefix="baked_")
    errs = 0
    for s in shots:
        v = pfile(p, "产出", d, ep, s["name"] + ".mp4")
        if not os.path.exists(v):
            continue
        dur = dur_of(v)
        found = []
        for frac in (0.3, 0.6, 0.85):
            jpg = os.path.join(tmpd, "%s_%d.jpg" % (s["name"], int(frac * 100)))
            try:
                _run([FF, "-hide_banner", "-loglevel", "error", "-y", "-ss", "%.2f" % (dur * frac),
                                "-i", v, "-frames:v", "1", "-vf", "scale=-2:960", jpg], timeout=30)
            except Exception:
                continue
            if not os.path.exists(jpg):
                continue
            r = _mk(["mediakit-cli", "image", "image-ocr", "--image-url", jpg])
            if not r:
                errs += 1
                continue
            for b in (r.get("ocr_result") or []):
                t = (b.get("content") or "").strip()
                if len(t) >= 2 and float(b.get("confidence") or 0) >= ratio:
                    found.append(t)
        if found:
            uniq = sorted(set(found))
            hits.append(s["name"])
            rows.append({"shot": s["name"], "text": uniq[:4]})
    out = {"shots": len(shots), "baked": rows, "errors": errs}
    if errs:
        out["err"] = MK_ERR.get("last") or ""
        try:
            log(p, "%s 自带字幕检测 OCR 失败 %d 次：%s" % (ep, errs, out["err"][:200]))
        except Exception:
            pass
    return out


def _asr_one(video, timeout=300):
    """对单个视频跑一次 ASR，返回 subtitles 列表（失败返回 None）。"""
    sub = _mk(["mediakit-cli", "video", "asr-subtitles", "--video-url", video,
               "--language", "cmn-Hans-CN", "--enable-confidence"])
    if not sub:
        return None
    res = _mk(["mediakit-cli", "shared", "query-task", "--task-id", sub["task_id"],
               "--poll-complete"], timeout)
    return (res or {}).get("subtitles")


def asr_check(p, ep):
    """把成片音轨转成文字，逐镜和首帧表的 line 比对。
    换原生音轨以后，这是唯一不靠人耳的验收口径。"""
    final = pfile(p, "产出", "成片", "%s_正式.mp4" % ep)
    if not os.path.exists(final):
        final = pfile(p, "产出", "成片", "%s_预览.mp4" % ep)
    if not os.path.exists(final):
        return None
    meta = _mk(["mediakit-cli", "video", "probe-video-metadata", "--video-url", final])
    if not meta or not meta.get("task_id"):
        return None
    if not _mk(["mediakit-cli", "shared", "query-task", "--task-id", meta["task_id"], "--poll-complete"], 300):
        return None
    sub = _mk(["mediakit-cli", "video", "asr-subtitles", "--video-url", final,
               "--language", "cmn-Hans-CN", "--enable-confidence=true", "--enable-speaker-info=true"])
    if not sub or not sub.get("task_id"):
        return None
    res = _mk(["mediakit-cli", "shared", "query-task", "--task-id", sub["task_id"], "--poll-complete"], 900)
    if not res or not res.get("subtitles"):
        return None
    ss = shots_of(p, ep)
    vodir = pfile(p, "产出", "配音", ep)
    offs, t = {}, 0.0
    for s in ss:
        offs[s["name"]] = t
        f = os.path.join(vodir, s["name"] + ".mp4")
        t += dur_of(f) if os.path.exists(f) else s["len"] / 24.0
    clean = lambda x: re.sub(r"[，。？！、,.?!…—\s“”\"'‘’]", "", x or "")
    items, by_shot = [], {}
    for s in ss:
        a = offs[s["name"]]
        f = os.path.join(vodir, s["name"] + ".mp4")
        real = dur_of(f) if os.path.exists(f) else s["len"] / 24.0
        b = a + real
        got = [c for c in res["subtitles"] if a - 0.15 <= c["start_time"] < b + 0.35]
        if not got:
            continue
        text = "".join(clean(c["subtitle_text"]) for c in got)
        vo_t = s.get("vo") if isinstance(s.get("vo"), str) else ""
        want = clean("".join(t for _, t in parse_line(s.get("line") or vo_t or "")))
        if not want:
            continue
        common = sum(1 for ch in want if ch in text)
        ratio = round(common / max(len(want), 1), 3)
        lim = round(real, 2)
        items += [{"shot": s["name"], "start": round(c["start_time"] - a, 2),
                   "end": min(round(c["end_time"] - a, 2), lim), "text": c["subtitle_text"],
                   "conf": round(c.get("confidence", 0), 3)} for c in got]
        by_shot[s["name"]] = {"text": text, "ratio": ratio, "ok": ratio >= 0.8}
    # 成片整体 ASR 偶尔漏掉很短的一句（例："凭什么"三字），对这类镜单独再测一次配音文件
    for s in ss:
        if s["name"] in by_shot:
            continue
        vo_t = s.get("vo") if isinstance(s.get("vo"), str) else ""
        want = clean("".join(t for _, t in parse_line(s.get("line") or vo_t or "")))
        if not want:
            continue
        f = os.path.join(vodir, s["name"] + ".mp4")
        if not os.path.exists(f):
            continue
        subs = _asr_one(f)
        if not subs:
            continue
        text = "".join(clean(x.get("subtitle_text")) for x in subs)
        ratio = round(sum(1 for ch in want if ch in text) / max(len(want), 1), 3)
        if ratio < 0.6:
            continue
        items += [{"shot": s["name"], "start": round(x.get("start_time", 0), 2),
                   "end": round(x.get("end_time", 0), 2), "text": x.get("subtitle_text"),
                   "conf": round(x.get("confidence", 0), 3)} for x in subs]
        by_shot[s["name"]] = {"text": text, "ratio": ratio, "ok": ratio >= 0.8, "src": "shot-asr"}
    summary = {"ok": sum(1 for v in by_shot.values() if v["ok"]),
               "checked": len(by_shot),
               "total": len(ss)}
    fp = pfile(p, "状态", "asr_%s.json" % ep)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    json.dump({"ep": ep, "source": os.path.basename(final), "summary": summary,
               "by_shot": by_shot, "items": items},
              open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"by_shot": by_shot, "summary": summary}


def do_episode(p, ep, mode="preview", force=False):
    """整集一条命令：渲一档 → 拼片 + 交付包 → 质检（含音轨 ASR）。
    正式档先过审片门，没达标就停在预览阶段并写清楚原因（--force 可越过，用于只重拼不改画面）。"""
    log(p, f"{ep} 整集流水线开始（{mode}）")
    if mode == "final" and not force:
        ok, acc, need, rej = review_gate(p, ep)
        if not ok:
            log(p, f"{ep} 正式档被审片门拦住：通过 {acc}/{len(shots_of(p, ep))}，需 {need}；先跑预览与审片")
            return
    do_render(p, ep, mode)
    prog(p, ep, stage="vo", mode=mode)
    do_vo(p, ep)
    prog(p, ep, stage="qc", mode=mode)
    do_qc(p, ep)
    prog(p, ep, stage="burn", mode=mode)
    do_burn(p, ep)
    prog(p, ep, stage="done", mode=mode)
    log(p, f"{ep} 整集流水线结束（{mode}）")


# ---------- 一键直出 ----------
# 分镜正文经常只有一句"苏念念叉腰，尖声"，没有参考图时若一律按空镜写，模型要么不给人、
# 要么自己编个路人对不上号。这里先判"这一镜有没有人"，再决定锁人还是锁景。
PF_HINTS = ("站", "坐", "走", "跑", "看", "说", "问", "喊", "叫", "抬", "转身", "低头", "抬头",
            "攥", "握", "推", "抱", "扶", "跪", "哭", "笑", "瞪", "指", "拍", "递", "抢",
            "追", "冲", "盯", "皱眉", "咬牙", "叹", "愣", "点头", "倚", "靠", "躺")


def person_names(p):
    """项目里已建档的人物名：取资产/人物/<名>_*.png 的第一段。"""
    out = []
    for fp in glob.glob(os.path.join(proj_dir(p), "资产", "人物", "*.png")):
        nm = os.path.basename(fp).split("_")[0]
        if nm and nm not in out:
            out.append(nm)
    return out


def has_person(p, shot):
    body = (shot.get("frame") or "") + (shot.get("motion") or "")
    if any(h in body for h in PF_HINTS):
        return True
    return any(nm and nm in body for nm in person_names(p))


def frame_ref_files(p, refs, ep=None, shot=None):
    """refs 名字 -> 本地资产文件（人物优先，其次场景，最后道具）；同一张图只取一次。
    同一角色/场景有多套造型时，按「镜头 looks > 该集 eps 区间 > 默认图」解析成片那一套。
    两槽挂同一张定妆图会让模型在画面里画两个人，所以按文件名去重。

    2026-12 起走 refcheck.resolve_ref：
    - refs 里写「陈知白·钦差蟒袍」这种造型全名也能挂对图（以前 A.resolve_file 只认本名，整条丢）
    - 群演卡命中就跳过（不进参考图，由 frame_prompt 转成文字约束）
    - 真解析不到的写日志，不再静默 continue
    """
    order = {"人物": 0, "场景": 1, "道具": 2}
    got, miss = [], []
    for nm in (refs or []):
        nm = str(nm).strip()
        if not nm:
            continue
        st, info = R.resolve_ref(p, nm, ep, shot)
        if st == "asset":
            fp = info["file"]
            nfp = os.path.normcase(os.path.abspath(fp))
            if any(nfp == os.path.normcase(os.path.abspath(x[1])) for x in got):
                continue
            if info.get("inferred"):          # refs 只写了造型名，自动认领到某角色的那一套
                label = "%s·%s" % (info["inferred"], info.get("look") or "")
            elif "·" in nm:
                label = nm
            else:
                lab = A.look_label(p, info["kind"], nm, ep, shot)
                label = nm + ("·" + lab if lab else "")
            got.append((order.get(info["kind"], 9), fp, label, info["kind"]))
        elif st == "groupcast":
            continue
        elif st == "look_missing":
            miss.append(nm + "（造型不存在）")
        else:
            miss.append(nm)
    got.sort(key=lambda x: x[0])
    if miss:
        log(p, "%s %s refs 解析不到，已跳过：%s"
            % (ep or "-", (shot or {}).get("name") or "-", "、".join(miss)))
    out = [x[1] for x in got]
    roles = ["%s（%s）" % (x[2], x[3]) for x in got]
    return out, roles


def lock_line(roles, person):
    """把参考图讲清楚：第几张是谁、必须保持一致，以及不许出现多余的人。"""
    if not roles:
        if person:
            return "人物造型按镜头描述塑造：只保留描述中提到的人物与人数，不要出现无关路人"
        return "画面以空间与陈设为主，不出现无法确定身份的人物特写"
    tags = ["<image%d>" % (i + 1) for i in range(len(roles))]
    people = [i for i, r in enumerate(roles) if "（人物）" in r]
    line = ""
    if len(people) == 1:
        line = ("人物形象严格沿用%s（%s）：同一张脸、同一发型、体型，"
                "服装的款式、颜色、面料与身上配件（领口、袖口、鞋履与配饰）全部照参考图，"
                "不要换装、不要另加衣物；画面里只保留这一位主要人物"
                % (tags[people[0]], roles[people[0]].replace("（人物）", "")))
    elif len(people) >= 2:
        line = ("人物形象严格沿用%s与%s（%s、%s）：面部、发型、体型、服装款式与配色（含领口、袖口、鞋履与配饰）"
                "都与各自参考图一致，不要互换、不要换装、不要多出第三个人"
                % (tags[people[0]], tags[people[1]],
                   roles[people[0]].replace("（人物）", ""), roles[people[1]].replace("（人物）", "")))
    scene = [i for i, r in enumerate(roles) if "（场景）" in r]
    if scene:
        tail = "场景形态与陈设沿用%s" % "与".join(tags[i] for i in scene)
        if line:
            line += "；" + tail + "，不要把它当成人物"
        else:
            line = tail + "，画面主体是人物的动作与神情"
    props = [i for i, r in enumerate(roles) if "（道具）" in r]
    if props:
        tail2 = "画面里的%s 是道具，外形、材质、颜色照参考图，不要变形、不要换成别的东西" % \
                "与".join(tags[i] for i in props)
        line += "；" + tail2 if line else tail2
    return line


APPEAR_WORDS = (
    "短发", "长发", "卷发", "直发", "发髻", "马尾", "刘海", "鬓角", "发色", "黑发",
    "眉", "眼", "瞳", "鼻梁", "嘴唇", "唇色", "脸型", "脸颊", "肤色", "皮肤", "身材", "身高", "锁骨",
    "针织衫", "毛衣", "衬衫", "西装", "外套", "大衣", "风衣", "夹克", "马甲", "卫衣", "T恤", "t恤",
    "长裤", "牛仔裤", "短裤", "裙子", "连衣裙", "半身裙", "礼服", "婚纱", "睡衣", "睡袍", "病号服",
    "校服", "制服", "工装", "围裙", "领带", "领口", "袖口", "口袋", "帆布鞋", "高跟鞋", "皮鞋", "靴",
    "项链", "耳环", "戒指", "手表", "发卡", "皮筋", "妆容", "素颜", "浓妆", "衣角", "衣摆",
)
# 这些动词说明从句在讲动作/神情，不能整句删掉（否则只剩"没有人的空镜"）
ACT_WORDS = (
    "走", "坐", "站", "靠", "躺", "转", "抬", "低", "伸", "握", "拿", "推", "拉", "抱", "看", "望",
    "盯", "笑", "哭", "皱", "咬", "闭", "张", "说", "问", "答", "喊", "咳", "叹", "摇", "点", "蹲",
    "跪", "扑", "退", "冲", "躲", "扶", "递", "接", "放", "收", "挡", "扯", "拽", "压", "靠向", "回头",
)


def strip_look(text):
    """有定妆/造型参考图时，把正文里的外貌与服装描述剥掉，只留动作、表情、空间与道具。
    H3 的实测口径：长文字外貌锚点会盖过参考图，把人物拉成"通用脸"，甚至换装。"""
    text = (text or "").strip()
    if not text:
        return text
    out = []
    for clause in re.split(r"(?<=[。；，、])", text):
        core = clause.strip("。；，、 ")
        if core and any(w in core for w in APPEAR_WORDS) and not any(v in core for v in ACT_WORDS):
            continue
        out.append(clause)
    res = "".join(out).strip()
    res = re.sub(r"[，、]{2,}", "，", res)
    return res.lstrip("，、；")


def frame_prompt(shot, roles, p=None):
    parts = []
    if p:
        # no_era：现代商品棚等「不在本剧时代里」的镜，主动跳过时代锚，免得古制前缀污染画面
        head = "" if shot.get("no_era") else lock_head(p)
        if head:
            parts.append(head)
    # 画面内容排第二，紧跟全局锁定之后。
    # 排在"参考说明/地点/服装"后面时，这些段落一长就把构图吃掉：实测同样的 frame，
    # 排后面出全身站姿证件照，排前面出半身、动作也对。
    body = (shot.get("frame") or "").strip() or (shot.get("motion") or "").strip()
    if body and any("（人物）" in r for r in roles):
        body = strip_look(body)      # 有定妆图就不再用文字复述长相与衣服，交给参考图
    if body:
        parts.append("画面内容（定格在这一镜的第一帧）：" + body.rstrip("。. "))
    if roles:
        parts.append("参考图说明：" + "；".join("<image%d>是%s" % (i + 1, r)
                                               for i, r in enumerate(roles)))
        if any("（人物）" in r for r in roles):
            # 人物定妆图是「上脸+下三视图」的拼版，不点明就会被当成画面版式抄进首帧
            parts.append("人物参考图是设定稿，画面里常有多个角度或多个人像：只取长相、发型、服装与配饰，"
                         "不要照搬它的排版、分格、白底和多视角排列")
    loc = (shot.get("loc") or "").strip()
    if loc:
        parts.append("本镜地点：%s（空间与陈设以参考图为准）" % loc)
    if p and roles:
        W = (lock_of(p) or {}).get("wardrobe_zh") or {}
        ps = [r.split("（")[0] for r in roles if "（人物）" in r]
        wl = []
        for nm in ps:
            base_nm, _, look = nm.partition("·")
            d = A.look_desc(p, "人物", base_nm, shot.get("ep") or shot.get("_ep"), shot)
            if d:
                wl.append("%s：%s" % (nm, d))
            elif look:          # 换装镜：参考图就是这一套，别再拿默认服装的旧口径去覆盖它
                continue
            elif base_nm in W:
                wl.append("%s：%s" % (nm, W[base_nm]))
        if wl:
            parts.append("人物服装（照参考图，不另加衣物）：" + "；".join(wl))
    # 群演：refs 里几乎不写、资产库里也不该有，全靠一张文字卡锁住服饰与人数。
    # 不显式约束时，模型对「三四十个百姓」的默认解每次都不一样，人物妆造也跟着漂。
    if p:
        raw = (shot.get("frame") or "") + (shot.get("motion") or "") + (shot.get("line") or "")
        cand = [str(x).strip() for x in (shot.get("refs") or [])]
        for c in (shot.get("cast") or []):
            cand.append(c.get("card") if isinstance(c, dict) else c)
        cand += [w for w in R.CROWD_WORDS if w in raw]
        gl = R.gc_lines(p, cand)
        if gl:
            parts.append("群演（没有参考图，按下列设定塑造，彼此长相不同，不得与主角共用同一张脸）："
                         + "；".join(gl))
            parts.append("群演只作背景与人群，不占据画面中心，不与主要人物做同等清晰的面部特写")
    hand = (shot.get("handoff") or "").strip()
    hand = re.sub(r"[，、；:：]\s*[）)]", "）", hand)   # 截断留下的"（…，）"清掉尾逗号
    anchors = [a for a in (shot.get("anchors") or []) if str(a).strip()]
    if hand or anchors:
        line = "接戏"
        if hand:
            line += "：" + hand.rstrip("。")
        if anchors:
            line += "；空间锚：" + "、".join(str(a).strip().rstrip("。") for a in anchors[:4])
        parts.append(line)
    parts.append(lock_line(roles, has_person(p, shot) if p else bool(roles)))
    # 画风只在这一句出现一次：tone 已含"电影级写实/浅景深"，就不再重复；
    # body 自己写了 9:16 / vertical 时也不重复画幅
    tone = ((shot.get("tone") or (lock_of(p) or {}).get("tone") or "")).strip() if p else ""
    style = tone or "电影级写实质感，浅景深"
    ratio = "" if ("9:16" in body or "vertical" in body.lower()) else "9:16 竖屏构图，"
    parts.append("%s%s，光线自然，人物面部与发型保持一致，画面无任何文字、字幕、水印、台标"
                 % (ratio, style))
    # 提示词里没写清构图时，模型会退回「概念设定图/多视角拼版」，一张首帧废成三格
    parts.append("只输出一幅完整画面：整幅一张照片，不分格、不做多视角拼版、不并排小图、不加边框")
    return "。".join(x.strip().rstrip("。. ") for x in parts if x) + "。"


def _wait_frame_lock(p, limit=720, stale_min=20):
    """serve 的首帧任务在跑时先让位：两个进程同时喂 Qwen 会抢显存。
    超过 stale_min 分钟还挂着的 running 记录视为残留（进程早退了、没人改状态），
    不再让位——否则一条昨晚的僵尸记录能让整剧首帧白等 12 分钟。"""
    fp = pfile(p, "状态", "帧任务.json")
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            tasks = json.load(open(fp, encoding="utf-8"))
        except Exception:
            return True
        now = time.time()
        live = 0
        for t in tasks:
            if t.get("state") != "running":
                continue
            st = (t.get("started") or t.get("at") or "").strip()
            try:
                ts = time.mktime(time.strptime(st, "%Y-%m-%d %H:%M:%S"))
            except Exception:
                ts = 0
            if ts and (now - ts) > stale_min * 60:
                continue
            live += 1
        if not live:
            return True
        time.sleep(10)
    return False


def prompt_pair(p, ep, name):
    """详情页要看的"真正提交给 ComfyUI 的两条提示词"：首帧一条、视频一条。
    人工存过 override 就用存下的，否则现场按规则生成；两条都给出自动版，方便对比/恢复。"""
    sp = pfile(p, "镜头", f"首帧表_{ep}.json")
    if not os.path.exists(sp):
        return {}
    d = json.load(open(sp, encoding="utf-8"))
    s = next((x for x in d.get("shots", []) if x.get("name") == name), None)
    if not s:
        return {}
    _files, roles = frame_ref_files(p, s.get("refs") or [], ep, s)
    fp_auto = frame_prompt(s, roles, p)
    hv_auto = h3_for(p, s)
    f_ov = (s.get("frame_prompt_override") or "").strip()
    v_ov = (s.get("h3_prompt_override") or "").strip()
    return {"frame": f_ov or fp_auto, "video": v_ov or hv_auto,
            "frame_auto": fp_auto, "video_auto": hv_auto,
            "frame_custom": bool(f_ov), "video_custom": bool(v_ov)}


def fill_frames(p, ep, only=None, tick=None):
    """只给"确实要渲的镜"补首帧，已有首帧的完全不碰。
    tick(本集已出, 本集第几张, 本集共几张, 镜名)：给全剧作业刷"现在做到哪儿"。"""
    ss = [s for s in shots_of(p, ep) if not only or s["name"] in only]
    need = [s for s in ss if not os.path.exists(pfile(p, "镜头", "首帧", f"首帧_{s['name']}.png"))]
    if not need:
        log(p, f"{ep} 首帧齐，不用补帧")
        return 0
    log(p, f"{ep} 缺首帧 {len(need)} 镜：{'、'.join(s['name'] for s in need)}")
    spec_fp = pfile(p, "镜头", f"首帧表_{ep}.json")
    spec = json.load(open(spec_fp, encoding="utf-8")) if os.path.exists(spec_fp) else {"shots": []}
    raw_by = {x["name"]: x for x in spec.get("shots", [])}
    okn = 0
    with gpu_lock("补首帧 %s" % ep, p=p):
        for i, s in enumerate(need, 1):
            t0 = time.time()
            _wait_frame_lock(p)
            up, why = ensure_comfy()
            if not up:
                log(p, f"补帧 {s['name']} 未出：{why}")
                continue
            raw = dict(raw_by.get(s["name"], s))
            raw["_ep"] = ep
            refs = list(raw.get("refs") or [])
            sc = scene_for_shot(p, raw)          # 分场标题锁场景：人工分镜没挂场景图也自动补
            if sc and sc not in refs:
                refs.append(sc)
            files, roles = frame_ref_files(p, refs, ep, raw)
            dst = pfile(p, "镜头", "首帧", "候选", "首帧_%s_%s.png" % (s["name"], time.strftime("%Y%m%d_%H%M%S")))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            pidbox = {}

            def _on_prompt(pid, nm=s["name"], e2=ep):
                pidbox["pid"] = pid
                submit_put(p, "frame", e2, nm, pid)

            try:
                from frame_engine import generate
                ok, msg, sec = generate(files, (raw.get("frame_prompt_override") or "").strip() or frame_prompt(raw, roles, p), dst,
                                        tag="%s_%s" % (ep, s["name"]), on_prompt=_on_prompt)
            except Exception as e:
                ok, msg = False, "生成器异常：%s" % e
            if pidbox.get("pid"):
                submit_fin(p, pidbox["pid"], "success" if ok else "failed", msg)
            if ok and os.path.exists(dst):
                official = pfile(p, "镜头", "首帧", f"首帧_{s['name']}.png")
                if not os.path.exists(official):
                    shutil.copy2(dst, official)
                okn += 1
                log(p, f"补帧 {i}/{len(need)} {s['name']} 完成 {(time.time()-t0)/60:.1f}min")
            else:
                log(p, f"补帧 {i}/{len(need)} {s['name']} 失败：{str(msg)[:200]}")
            prog(p, ep, stage="frames", frame="%d/%d" % (i, len(need)), frames_ok=okn)
            if tick:
                tick(okn, i, len(need), s["name"])
    log(p, f"{ep} 补帧结束 {okn}/{len(need)}")
    return okn


def do_direct(p, ep, mode):
    """一键直出：补缺帧 → 只渲还没出片的镜 → 配音拼片 → 质检 → 烧字幕。
    与整集流水线唯一的差别：不吃审片门（用户要的是立刻看到成片），已有的绝不重跑。"""
    ss = shots_of(p, ep)
    if not ss:
        log(p, f"{ep} 无镜头表")
        return
    todo = []
    for s in ss:
        ok, why, h = shot_ready(p, ep, s, mode)
        if not ok:
            todo.append(s)
    log(p, f"{ep} 一键直出开始（{mode}）：待渲 {len(todo)} 镜 / 共 {len(ss)} 镜，"
           f"已有 {len(ss)-len(todo)} 镜跳过（指纹一致）")
    prog(p, ep, stage="direct", mode=mode, total=len(ss), plan=[s["name"] for s in todo])
    if not comfy_up():
        okc, why = ensure_comfy()
        log(p, f"ComfyUI 自检：{why}")
        if not okc:
            log(p, f"{ep} 一键直出中止：{why}")
            prog(p, ep, stage="direct-abort", note=why)
            return
    fill_frames(p, ep, [s["name"] for s in todo])
    do_render(p, ep, mode, gate=False)
    prog(p, ep, stage="vo")
    do_vo(p, ep)
    prog(p, ep, stage="qc")
    do_qc(p, ep)
    prog(p, ep, stage="burn")
    do_burn(p, ep)
    prog(p, ep, stage="done")
    log(p, f"{ep} 一键直出结束（{mode}）")


def all_eps(p):
    """整剧可用的集：镜头/ 下有 shots_E##.json 或 首帧表_E##.json 的都算。
    有的项目（如《假钦差》）只回填了首帧表、没有 shots_E##.json，
    旧写法只认 shots_ 前缀，会误判成「没有镜头表，无法补首帧」。
    环境变量 DB_ALL_EPS=E05,E06 可以只跑指定集——给全剧作业做小样验证用，正式跑不要设。"""
    d = pfile(p, "镜头")
    if not os.path.isdir(d):
        return []
    eps = set()
    for f in os.listdir(d):
        for pat in (r"shots_(E\d\d)\.json$", r"首帧表_(E\d\d)\.json$"):
            m = re.match(pat, f)
            if m:
                eps.add(m.group(1))
    eps = sorted(eps)
    lim = (os.environ.get("DB_ALL_EPS") or "").strip()
    if lim:
        eps = [e for e in eps if e in [x.strip() for x in lim.split(",") if x.strip()]]
    return eps


# 场景同义词：剧本里写"园子/别墅/卧室"，资产库叫"花园/别墅客厅/主卧"
SCENE_SYN = {"园子": "花园", "庭院": "花园", "别墅": "别墅客厅", "卧室": "主卧",
             "办公室": "会议室", "公司": "会议室", "电梯": "玄关", "门口": "玄关",
             "酒店": "宴会厅", "婚礼": "宴会厅", "楼下": "商场", "车里": "保姆车",
             "回廊": "玄关", "走廊": "玄关", "楼道": "玄关", "院子": "花园", "老宅": ""}
AUDIO_MARK = ("音场：", "配乐：", "音效：", "环境声：", "音场:", "配乐:")


def _scene_names(p):
    out = []
    for fp in glob.glob(os.path.join(proj_dir(p), "资产", "场景", "*.png")):
        nm = os.path.splitext(os.path.basename(fp))[0]
        if nm and nm not in out:
            out.append(nm)
    return out


def _asset_names(p, sub):
    out = []
    for fp in glob.glob(os.path.join(proj_dir(p), "资产", sub, "*.png")):
        nm = os.path.splitext(os.path.basename(fp))[0]
        nm = re.sub(r"_\d{8}_\d{6}$", "", nm)          # 定型稿带时间戳
        if nm and not nm.endswith("_定妆底图") and nm not in out:
            out.append(nm)
    return out


def _loc_text(head):
    '''"## EP005-SC001 内 · 顾宅花园 · 午后" -> "内 · 顾宅花园 · 午后"'''
    m = re.match(r"##\s*(?:EP\d{3})?-?SC\d{3}\s*(.+)$", (head or "").strip())
    return (m.group(1).strip(" 　·") if m else "")


def _scene_of_head(head, scenes, syn=None):
    """分场标题里的地点 -> 项目自己的场景英文名。
    syn 只给 project1 那种"门口=玄关"的现代剧同义词用；项目有自己的场景表时传空，
    否则「贡院门口」会被同义词表认成「玄关」，古装镜就被写成现代别墅门厅。"""
    for nm in scenes:
        if nm in (head or ""):
            return nm
    for k, v in (syn or {}).items():
        if k in (head or "") and v in scenes:
            return v
    return ""


# 分场标题里的地点词 -> 场景资产。长名先试（"顶层餐厅"先于"餐厅"），避免"老宅宴会厅"只命中"餐厅"。
SCENE_KW = {
    "宴会厅": ("宴会厅", "寿宴", "婚宴", "酒会", "满月酒"),
    "法式餐厅": ("法式", "西餐厅", "西餐"),
    "顶层餐厅": ("顶层", "高空", "观景餐厅"),
    "餐厅": ("餐厅", "饭厅", "包间"),
    "别墅客厅": ("客厅", "起居室", "会客厅"),
    "玄关": ("玄关", "回廊", "走廊", "楼道", "门厅", "大门口"),
    "主卧": ("主卧", "卧室", "客房", "房间"),
    "书房": ("书房",),
    "画室": ("画室",),
    "厨房": ("厨房", "灶台"),
    "花园": ("花园", "院子", "庭院", "园子", "草坪"),
    "会议室": ("会议室", "办公室", "公司"),
    "商场": ("商场", "车库", "地下车库", "商场门口"),
    "民政局": ("民政局", "登记处"),
    "发布会厅": ("发布会", "会场"),
    "湖边": ("湖边", "湖岸"),
    "农场": ("农场", "田地"),
}


def scene_of_loc(p, loc):
    """一镜的地点（分场标题）-> 场景资产名；找不到返回空。
    先按资产名整体命中，再按关键词表兜底，保证"同一分场的每一镜挂同一张场景图"。"""
    loc = (loc or "").strip()
    if not loc:
        return ""
    scenes = _scene_names(p)
    for nm in sorted(scenes, key=len, reverse=True):
        if nm and nm in loc:
            return nm
    for nm in sorted(scenes, key=len, reverse=True):
        for kw in SCENE_KW.get(nm, ()):
            if kw in loc:
                return nm
    return ""


def scene_for_shot(p, s):
    """本镜锁定的场景：以分场标题（loc）为准；loc 推不出来才退回 refs 里已有的场景图。
    人工分镜只写"内 · 顾家老宅宴会厅 · 中午"，出帧/出片也会自己挂上宴会厅。"""
    sc = scene_of_loc(p, s.get("loc") or "")
    if sc:
        return sc
    scenes = set(_scene_names(p))
    for r in (s.get("refs") or []):
        if r in scenes:
            return r
    return ""


def lock_scenes(p, ep=None, write=True):
    """按剧本分场标题给每一镜补场景锁定（refs 里的场景图 + loc/sec）。
    只补不改：已经挂了场景的镜原样保留；改前整表备份。返回 [(集, 镜, 场景)]。"""
    changed = []
    eps = [ep] if ep else all_eps(p)
    for e in eps:
        fp = pfile(p, "镜头", f"首帧表_{e}.json")
        if not os.path.exists(fp):
            continue
        d = json.load(open(fp, encoding="utf-8"))
        if not d.get("shots"):
            continue
        secs = script_scenes(p, e)
        lo = 0
        local = []
        for s in d["shots"]:
            if not (s.get("loc") or "").strip() and secs:
                body = ((s.get("frame") or "") + " " + (s.get("line") or "")).strip()
                i, _ = _sec_pick(secs, body, lo)
                if i >= 0:
                    lo = i
                    s["loc"] = _loc_text(secs[i][0])
                    m = re.search(r"SC\d{3}", secs[i][0])
                    if m:
                        s["sec"] = m.group(0)
            sc = scene_for_shot(p, s)
            if sc:
                s["scene"] = sc
                refs = list(s.get("refs") or [])
                others = [r for r in refs if r in set(_scene_names(p)) and r != sc]
                if others or sc not in refs:
                    for r in others:
                        refs.remove(r)
                    if sc not in refs:
                        refs.append(sc)
                    s["refs"] = refs
                    local.append((e, s["name"], (others[0] if others else "") + "->" + sc))
        if local:
            changed += local
            if write:
                shutil.copy2(fp, fp + ".bak_" + time.strftime("%Y%m%d_%H%M%S"))
                json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
                log(p, f"{e} 场景锁定：补 {len(local)} 镜")
    return changed



def _sec_pick(secs, body, lo=0):
    """按画面正文在剧本里定位分场，只允许往前走（镜序推进），返回 (idx, score)。
    正文只是一个"她继续剪"的动作用句时匹配不上，直接沿用上一镜的分场——这是本集
    的地点上下文，不能因为一句话写得含糊就丢掉。"""
    if not secs or not body:
        return (lo if secs else -1), 0.0
    b2 = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", body)
    if len(b2) < 3:
        return lo, 0.0
    bs = set(b2[i:i + 3] for i in range(len(b2) - 2))
    best, bi = 0.0, -1
    for i, (h, t) in enumerate(secs):
        if i < lo:
            continue
        t2 = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", t)
        ts = set(t2[j:j + 3] for j in range(max(0, len(t2) - 2)))
        if not ts:
            continue
        sc = len(bs & ts) / float(len(bs))
        if sc > best:
            best, bi = sc, i
    if bi < 0 or best < 0.12:
        return lo, best
    return bi, best


_SC_CACHE = {}


def script_scenes(p, ep):
    """把 剧本/剧本合集.md 里本集的分场取出来，返回 [(小标题, 正文)]。
    用于自动建表时按画面正文反查"这一镜里有谁"——镜头表里常写"她/他"，AI 不知道是谁。"""
    key = (p, ep)
    if key in _SC_CACHE:
        return _SC_CACHE[key]
    fp = pfile(p, "剧本", "剧本合集.md")
    if not os.path.exists(fp):
        _SC_CACHE[key] = []
        return []
    try:
        txt = open(fp, encoding="utf-8").read()
    except Exception:
        _SC_CACHE[key] = []
        return []
    tag = "EP%03d" % int(re.sub(r"\D", "", ep) or 0)
    secs = []
    for blk in re.split(r"\n(?=##\s)", txt):
        if not blk.startswith("##"):
            continue
        head = blk.split("\n", 1)[0]
        if tag in head:
            secs.append((head, blk))
    _SC_CACHE[key] = secs
    return secs


def _cast_from_script(p, ep, body, people):
    """按画面正文在剧本里逐行找最像的一句；那句里点名了谁就用谁，写"她/他"就往前
    回溯最近一个点了名的行——这是共指消解里最便宜也最够用的一招。"""
    if not body or not people:
        return []
    secs = script_scenes(p, ep)
    if not secs:
        return []

    def sh(t):
        t = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", t or "")
        return set(t[i:i + 3] for i in range(max(0, len(t) - 2)))

    lines = []
    for si, (h, t) in enumerate(secs):
        for ln in t.split("\n"):
            if ln.strip():
                lines.append(ln.strip())
    if not lines:
        return []
    bs = sh(body)
    if not bs:
        return []
    best, bi = 0.0, -1
    for i, ln in enumerate(lines):
        ts = sh(ln)
        if not ts:
            continue
        sc = len(bs & ts) / float(len(bs))
        if sc > best:
            best, bi = sc, i
    if bi < 0 or best < 0.25:
        return []

    def names_in(t):
        hit = [(t.find(nm), nm) for nm in people if nm in t]
        return [nm for _, nm in sorted(hit)]

    hit = names_in(lines[bi])
    if hit:
        return hit[:2]
    for k in range(bi - 1, max(-1, bi - 12), -1):          # 往前回溯，谁最后被提到就是他/她
        hit = names_in(lines[k])
        if hit:
            return hit[:2]
    return []


def _top_people(p, ep, people, n=2):
    """本集剧本里出场次数最多的 n 个人——"两人"镜头推不出第二张脸时用来补位。"""
    secs = script_scenes(p, ep)
    if not secs:
        return []
    txt = "\n".join(t for _, t in secs)
    cnt = sorted(((txt.count(nm), nm) for nm in people), key=lambda kv: -kv[0])
    return [nm for c, nm in cnt if c > 0][:n]


def _scene_from_script(p, ep, body, scenes):
    """画面里没写场景名时，回剧本按分场标题里的地点反推（"顾宅花园" → 花园）。
    不挂场景的镜会被模型自由发挥背景，同一集里环境跳来跳去比"挂错一个近似场景"更糟。"""
    if not body or not scenes:
        return ""
    secs = script_scenes(p, ep)
    if not secs:
        return ""
    body2 = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", body)
    if len(body2) < 3:
        return ""
    bs = set(body2[i:i + 3] for i in range(len(body2) - 2))
    best, bi = 0.0, -1
    for i, (h, t) in enumerate(secs):
        t2 = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", t)
        ts = set(t2[j:j + 3] for j in range(max(0, len(t2) - 2)))
        if not ts:
            continue
        sc = len(bs & ts) / float(len(bs))
        if sc > best:
            best, bi = sc, i
    if bi < 0 or best < 0.2:
        return ""
    head = secs[bi][0]
    for nm in scenes:
        if nm in head:
            return nm
    for k, v in SCENE_SYN.items():
        if k in head and v in scenes:
            return v
    return ""


def build_frame_table(p, ep):
    """给只有 shots_E*.json（旧格式，没有首帧表）的集自动写一份首帧表。
    画面正文取 prompt 里"音场/配乐"之前的描述；台词从 `<d>…</d>` 与"名字：内容"里抽出来，
    并从画面正文里删掉（否则模型会把台词画进画面）；refs 按资产库里真实存在的人物/场景命中。
    这是**规则推导**，不保证导演级准确——生成后要人过一眼。"""
    sp = pfile(p, "镜头", f"shots_{ep}.json")
    if not os.path.exists(sp):
        log(p, f"{ep} 没有镜头表，跳过建首帧表")
        return None
    d = json.load(open(sp, encoding="utf-8"))
    people = person_names(p)
    scenes = _scene_names(p)
    spk = r"(%s)(?:[（(][^）)]*[）)])?[：:]([^。\n<]{2,90})" % "|".join(map(re.escape, people)) if people else None

    def pick_lines(t):
        out = []
        if not spk:
            return out
        for m in re.finditer(spk, t):
            who, say = m.group(1), m.group(2).strip(" ，,。")
            if say and (not out or out[-1] != "%s：%s" % (who, say)):
                out.append("%s：%s" % (who, say))
        return out

    shots = []
    for s in d.get("shots", []):
        txt = s.get("prompt") or ""
        for mk in AUDIO_MARK:
            i = txt.find(mk)
            if i >= 0:
                txt = txt[:i]
        txt = txt.strip(" 。；\n")
        # 1) <d> 里的台词算对白
        line = pick_lines(" ".join(m.group(1) for m in re.finditer(r"<d>(.*?)</d>", txt, re.S)))
        # 2) 再抽 <d> 外的"名字：内容"（有的镜头直接写）
        bare = re.sub(r"台词[：:]?\s*<d>.*?</d>", "", txt, flags=re.S)
        bare = re.sub(r"<d>.*?</d>", "", bare, flags=re.S)
        for x in pick_lines(bare):
            if x not in line:
                line.append(x)
        body = re.sub(r"[（(][^）)]*[）)]", "", bare)          # 去掉（表演提示）
        body = re.sub(r"台词[：:]\s*", "", body)
        body = re.sub(r"\s{2,}", " ", body).strip(" ，,。；\n")
        for x in line:                                        # 台词句若还残留在正文里，删掉
            body = body.replace(x.split("：", 1)[1], "")
        body = re.sub(r"[，,]{2,}", "，", body).strip(" ，,。；\n") or txt
        refs = []
        src = body or txt                                     # 只认"画面里写了谁"，台词说话人不算
        for nm in people:
            if nm in src and nm not in refs:
                refs.append(nm)
        refs = refs[:2]                                       # 一镜最多两张脸，再多模型会乱
        shots.append({"name": s.get("name"), "refs": refs,
                      "len": int(round(float(s.get("sec") or 5) * 24)),
                      "frame": body, "motion": "",
                      "line": "。".join(line), "motion_en": "",
                      "spk": [x.split("：", 1)[0] for x in line]})
    # 第 1.5 遍：给每一镜定"分场地点"。剧本分场标题里写着 内/外 · 地点 · 时段，这一镜在
    # 哪个分场就挂哪个场景资产——不然模型只能自由发挥背景（E05 就把花园画成了电梯厅）。
    secs = script_scenes(p, ep)
    props = _asset_names(p, "道具")
    lo, last_scene, last_loc, last_sec = 0, "", "", ""
    for x in shots:
        idx, score = _sec_pick(secs, x["frame"], lo) if secs else (-1, 0)
        if idx >= 0:
            lo = idx
            head = secs[idx][0]
            last_loc = _loc_text(head)
            m = re.search(r"SC\d{3}", head)
            last_sec = m.group(0) if m else ""
            last_scene = scene_of_loc(p, last_loc) or last_scene
        # 分场匹配不上时沿用上一镜的场景（同一场戏的后续镜不该因为一句话对不上就丢场景）
        if last_loc:
            x["loc"] = last_loc
            x["sec"] = last_sec
        if last_scene and last_scene not in x["refs"]:
            x["refs"] = x["refs"] + [last_scene]
        pr = [nm for nm in props if nm in x["frame"] and nm not in x["refs"]]
        if pr and len(x["refs"]) < 4:
            x["refs"].append(pr[0])
    # 第二遍：画面里写"她/他"的镜推一下到底是谁。顺序是：本镜开口的说话人 → 上一镜主体
    # （连续动作最常见）→ 剧本行共指 → 本集出场最多者；单数代词还要过一道性别筛，
    # 否则"她把汤倒进水槽"会被上一镜的顾北辰顶掉。
    FEM = {"苏念念", "王姨", "小美", "苏母", "顾夫人"}
    MAL = {"顾北辰", "苏强", "顾老爷子"}

    def _g(nm):
        if nm in FEM:
            return "f"
        if nm in MAL:
            return "m"
        if re.search(r"夫人|母|姨|姐|妹|美|女", nm):
            return "f"
        if re.search(r"爷|叔|哥|强|总|父|生", nm):
            return "m"
        return "?"

    TWO = re.compile(r"两人|二人|两个人|双人|对峙|并肩|相互|对面|拉住|抱住|递给|越过|"
                     r"身后|身旁|旁边|一起|同框|迎面|擦肩")
    first_p = _top_people(p, ep, people, 1)
    prev_p = []
    for x in shots:
        ps = [r for r in x["refs"] if r in people]
        if ps:
            prev_p = ps
            x["refs_src"] = "text"
            x.pop("spk", None)
            continue
        sp = x.pop("spk", []) or []
        cast = _cast_from_script(p, ep, x["frame"], people)
        body = x["frame"]
        f_pron = bool(re.search(r"她|她们", body))
        m_pron = bool(re.search(r"他|他们", body))
        pick, src = [], ""
        if TWO.search(body) and (sp or cast):
            pick, src = (sp or cast)[:2], "two"
            if len(pick) < 2:
                for nm in (cast + prev_p + _top_people(p, ep, people)):
                    if nm not in pick:
                        pick.append(nm)
                    if len(pick) == 2:
                        break
                src = "two+top"
        elif f_pron or m_pron:
            gender = "f" if (f_pron and not m_pron) else ("m" if (m_pron and not f_pron) else "")
            pool = []
            for xs in (sp, prev_p, cast, first_p):
                for nm in (xs or []):
                    if nm and nm not in pool:
                        pool.append(nm)
            cand = [nm for nm in pool if _g(nm) == gender] if gender else pool
            if cand:
                pick = [cand[0]]
            elif gender:                    # 池子里没有对得上性别的，用本集同性别出场最多的人
                pick = [nm for nm in _top_people(p, ep, people, 4) if _g(nm) == gender][:1]
            if pick:
                src = ("speaker" if pick[0] in sp else
                       ("prev" if pick[0] in prev_p else
                        ("script" if pick[0] in cast else "top")))
        if pick:
            others = [r for r in x["refs"] if r not in people]
            x["refs"] = pick + others
            x["refs_src"] = src
            prev_p = pick          # 下一镜的"上一个主体"要跟着走，否则连续动作会断人
        x["refs_src"] = x.get("refs_src") or ""
    out = {"episode": ep, "source": "auto_from_shots",
           "at": time.strftime("%Y-%m-%d %H:%M:%S"), "shots": shots}
    fp = pfile(p, "镜头", f"首帧表_{ep}.json")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    json.dump(out, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    nl = sum(1 for s in shots if s["line"])
    np_ = sum(1 for s in shots if s["refs"])
    log(p, f"{ep} 已按镜头表生成首帧表：{len(shots)} 镜，{np_} 镜挂上参考图，{nl} 镜抽到台词"
           + ("；没匹配到人物的镜只能文生图" if np_ < len(shots) else ""))
    _SHOTS_CACHE.pop((p, ep), None)
    return out


def frames_all(p, only_ep=None):
    """整剧补首帧：缺首帧表的集先按镜头表推一份，然后逐集补缺，已有的不碰。"""
    eps = [only_ep] if only_ep else all_eps(p)
    if not eps:
        log(p, "没有镜头表，无法补首帧")
        return 0
    tot = 0
    for e in eps:
        if not os.path.exists(pfile(p, "镜头", f"首帧表_{e}.json")):
            build_frame_table(p, e)
        tot += len(shots_of(p, e))
    log(p, f"全剧首帧：{len(eps)} 集共 {tot} 镜，开始补缺")
    n = 0
    prog(p, "ALL", stage="frames", total=tot, frames_ok=0,
         eps=["%s:%d" % (e, len(shots_of(p, e))) for e in eps])
    for i, e in enumerate(eps, 1):
        prog(p, "ALL", stage="frames", cur=e, ep_pos="%d/%d" % (i, len(eps)), frames_ok=n, total=tot)

        def _tk(okn, k, cnt, nm, e=e, i=i, base=n):
            prog(p, "ALL", stage="frames", cur=e, ep_pos="%d/%d" % (i, len(eps)),
                 frames_ok=base + okn, total=tot, frame="%s %d/%d" % (nm, k, cnt))

        n += fill_frames(p, e, tick=_tk)
        prog(p, "ALL", stage="frames", cur=e, ep_pos="%d/%d" % (i, len(eps)),
             frames_ok=n, total=tot, last_ep=e)
    prog(p, "ALL", stage="done", frames_ok=n, total=tot)
    log(p, f"全剧首帧结束：本次新出 {n} 张 / 需 {tot}")
    return n


def render_all(p, mode, force=False):
    """整剧逐集出片（不拼片、不质检）。"""
    eps = all_eps(p)
    tot = sum(len(shots_of(p, e)) for e in eps)
    log(p, f"全剧 {mode}：{len(eps)} 集共 {tot} 镜")
    prog(p, "ALL", stage="render", total=tot, mode=mode, plan=[])
    for i, e in enumerate(eps, 1):
        prog(p, "ALL", stage="render", cur=e, ep_pos="%d/%d" % (i, len(eps)), model=mode)
        do_render(p, e, mode, force=force, gate=False)
        prog(p, "ALL", stage="render", cur=e, ep_pos="%d/%d" % (i, len(eps)), last_ep=e)
    prog(p, "ALL", stage="render-done", mode=mode)
    log(p, f"全剧 {mode} 结束")


def direct_all(p, mode):
    """全剧一键直出：每集 补首帧 → 只渲缺的 → 配音拼片 → 质检 → 烧字幕。
    每集结束就把该集成片落地，断在中途可以从该集续跑（进度文件记到哪一集）。"""
    eps = all_eps(p)
    log(p, f"全剧一键直出（{mode}）开始：{len(eps)} 集")
    prog(p, "ALL", stage="direct", mode=mode, eps=eps, done_eps=[], fail_eps=[])
    done, fail = [], []
    for i, e in enumerate(eps, 1):
        prog(p, "ALL", stage="direct", cur=e, ep_pos="%d/%d" % (i, len(eps)),
             done_eps=done, fail_eps=fail, mode=mode)
        try:
            if not os.path.exists(pfile(p, "镜头", f"首帧表_{e}.json")):
                build_frame_table(p, e)
            do_direct(p, e, mode)
            done.append(e)
        except Exception as ex:
            log(p, f"{e} 直出异常：{ex}")
            fail.append([e, str(ex)[:120]])
        prog(p, "ALL", stage="direct", cur=e, ep_pos="%d/%d" % (i, len(eps)),
             done_eps=done, fail_eps=fail, last_ep=e)
    prog(p, "ALL", stage="done", done_eps=done, fail_eps=fail, mode=mode)
    log(p, f"全剧一键直出结束（{mode}）：成 {len(done)} 集，挂 {len(fail)} 集"
           + ("；挂的：" + "、".join(x[0] for x in fail) if fail else ""))


def fit_lens(p, ep):
    """按自然语速检查每镜台词时长，把装不下的镜头时长往上抬（12 帧为步进），原表先备份。
    只加长不缩短——画面节奏由人定，这里只保证台词念得完、不被压成快进。"""
    fp = pfile(p, "镜头", f"首帧表_{ep}.json")
    if not os.path.exists(fp):
        log(p, f"{ep} 没有首帧表，无从调整")
        return []
    shutil.copy2(fp, fp.replace(".json", f"_bak_{time.strftime('%Y%m%d_%H%M%S')}.json"))
    d = json.load(open(fp, encoding="utf-8"))
    changes = []
    for s in d.get("shots", []):
        ls = line_seconds(s.get("line", ""))
        if not ls:
            continue
        need = int(-(-(0.5 + ls + 0.35) * 24 // 1))
        need = int(-(-need // 12) * 12)
        if need > int(s.get("len", 120)):
            changes.append((s["name"], s.get("len", 120), need, ls))
            s["len"] = need
    if changes:
        json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for n, a, b, ls in changes:
        log(p, f"{n} 台词 {ls}s 装不下 {a/24:.2f}s → 加长到 {b/24:.2f}s")
    log(p, f"{ep} 台词时长检查：{len(changes)} 镜加长，{len(d.get('shots', []))} 镜已检")
    return changes


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    p, op = args[0], args[1]
    ep = args[2] if len(args) > 2 else None
    only = [args[3]] if len(args) > 3 and ep else None
    if op in ("preview", "final", "hero", "multi", "link"):
        do_render(p, ep, op, only=only, force="--force" in sys.argv)
    elif op == "vo":
        do_vo(p, ep)
    elif op == "burn":
        do_burn(p, ep)
    elif op == "dub":
        do_dub(p, ep)
    elif op == "qc":
        do_qc(p, ep)
    elif op == "fit":
        fit_lens(p, ep)
    elif op == "pace":
        do_pace(p, ep, "final" if "--final" in sys.argv else "preview")
    elif op == "episode":
        do_episode(p, ep, "preview")
    elif op == "episode_final":
        do_episode(p, ep, "final", force="--force" in sys.argv)
    elif op == "direct_preview":
        do_direct(p, ep, "preview")
    elif op == "direct_final":
        do_direct(p, ep, "final")
    elif op == "stitch_preview":
        if ep in (None, "ALL"):
            stitch_all(p, "预览")
        else:
            stitch_ep(p, ep, "预览")
    elif op == "stitch_final":
        if ep in (None, "ALL"):
            stitch_all(p, "正式")
        else:
            stitch_ep(p, ep, "正式")
    elif op == "pack":
        ss = shots_of(p, ep)
        tier = "正式" if os.path.exists(pfile(p, "产出", "正式", ep, ss[0]["name"] + ".mp4")) else "预览"
        pack_ep(p, ep, pfile(p, "产出", "成片", "%s_%s.mp4" % (ep, tier)), tier)
    elif op == "stamp":
        backfill_stamps(p, ep)
    elif op == "assets_all":
        import asset_gen as AG
        sel = (only[0] if only else "") or ""
        kinds = None if sel in ("", "ALL", "ASSETS") else [x for x in sel.split(",") if x]
        AG.run_all(p, kinds, force=("--force" in sys.argv), log=lambda m: log(p, m))
    elif op == "asset_gen":
        import asset_gen as AG
        sel = (only[0] if only else "") or ""
        kind, _, nm = sel.partition("|")
        if not (kind and nm):
            log(p, "asset_gen 参数应为 类型|名字")
            sys.exit(2)
        r = AG.gen_one(p, kind, nm, log=lambda m: log(p, m))
        log(p, "资产重出：%s · %s → %s" % (kind, nm, "成功" if r.get("ok") else ("失败：" + str(r.get("msg")))))
        if not r.get("ok"):
            sys.exit(1)
    elif op == "frames_all":
        frames_all(p, None if ep in (None, "ALL") else ep)
    elif op == "lock_scenes":
        ch = lock_scenes(p, None if ep in (None, "ALL") else ep)
        log(p, f"场景锁定完成：{len(ch)} 镜补场景图")
    elif op == "tables_all":
        n = 0
        for e in all_eps(p):
            if not os.path.exists(pfile(p, "镜头", f"首帧表_{e}.json")):
                build_frame_table(p, e)
                n += 1
        log(p, f"建表结束：新写 {n} 份首帧表（已有的不动，人工表不会被覆盖）")
    elif op == "render_all":
        render_all(p, "final" if "--final" in sys.argv else "preview", force="--force" in sys.argv)
    elif op == "direct_all_preview":
        direct_all(p, "preview")
    elif op == "direct_all_final":
        direct_all(p, "final")
    else:
        print("unknown op:", op, flush=True)
        sys.exit(2)
