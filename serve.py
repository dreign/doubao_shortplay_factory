"""豆包短剧工厂 · 本地控制台（纯标准库，端口 8901）
启动: python serve.py     打开 http://127.0.0.1:8901
"""
import glob, json, os, random, re, shutil, subprocess, sys, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import script_engine as SE

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ_ROOT = os.path.join(HERE, "projects")
CFG = json.load(open(os.path.join(HERE, "recipes.json"), encoding="utf-8"))
PORT = 8901
COMFY = "http://127.0.0.1:8188"
JOBS_FP = os.path.join(HERE, "jobs.json")
JOBS = []              # 全部作业，按创建时间顺序追加；接口返回时倒序
PROCS = {}             # job id -> Popen（只在本进程生命周期内有效）
JLOCK = threading.RLock()
SEQ = [0]


# ---------- 作业中心 ----------
def pid_alive(pid):
    """进程判活统一走 worker（OpenProcess 优先，tasklist 兜底），避免两处口径不一致。"""
    try:
        import worker as W
        return W._pid_alive(pid)
    except Exception:
        return True      # 查不了就当作还活着，宁可留 running 也不误判


def jobs_load():
    """控制台重启后：worker 是 detached 的，很可能还在跑。
    进程还活着就保留 running（下面的 scheduler 会把它的 pid 轮询回来），
    进程死了才标成「进程失联」，并保留进度文件供续跑。"""
    global JOBS
    if os.path.exists(JOBS_FP):
        try:
            JOBS = json.load(open(JOBS_FP, encoding="utf-8"))
        except Exception:
            JOBS = []
    for j in JOBS:
        if j.get("state") == "running" and not pid_alive(j.get("pid") or 0):
            j["state"] = "failed"
            j["note"] = (j.get("note") or "") + "｜进程已失联（进度见 状态/进度_%s.json，可直接续跑）" % (j.get("ep") or "")
            j["ended"] = j.get("ended") or time.time()
    save_jobs()


def save_jobs():
    tmp = JOBS_FP + ".tmp"
    json.dump(JOBS, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, JOBS_FP)


def new_job(p, op, ep, shot, force):
    SEQ[0] += 1
    jid = time.strftime("J%m%d-%H%M%S") + f"-{SEQ[0]}"
    job = {"id": jid, "p": p, "op": op, "ep": ep, "shot": shot, "force": bool(force),
           "state": "queued", "created": time.time(), "started": None, "ended": None,
           "pid": None, "rc": None, "note": ""}
    JOBS.append(job)
    return job


def find_job(jid):
    for j in JOBS:
        if j["id"] == jid:
            return j
    return None


def running_job(p=None):
    for j in JOBS:
        if j["state"] == "running" and (p is None or j["p"] == p):
            return j
    return None


def queued_jobs(p=None):
    return [j for j in JOBS if j["state"] == "queued" and (p is None or j["p"] == p)]


def submit_load(p):
    """worker 提交给 ComfyUI 的任务登记表（prompt_id → 镜名），用来把 ComfyUI 队列翻成人话。"""
    fp = os.path.join(pdir(p), "状态", "comfy_submit.json")
    try:
        d = json.load(open(fp, encoding="utf-8"))
        return d if isinstance(d, list) else []
    except Exception:
        return []


def comfy_board(p):
    """本机 ComfyUI 的实时队列 + 我们提交过的任务台账，合成一块能给前端直接画的东西。
    不在台账里的 prompt 也会列出来（标"外部/未知"），避免"ComfyUI 在跑但控制台看不见"。"""
    reg = submit_load(p)
    by = {x.get("pid"): x for x in reg if x.get("pid")}
    live, online, total, err = [], False, 0, ""
    try:
        q = json.load(urllib.request.urlopen(COMFY + "/queue", timeout=6))
        online = True
        for i, it in enumerate(q.get("queue_running") or []):
            live.append({"pid": it[1], "state": "running", "pos": 0})
        for i, it in enumerate(q.get("queue_pending") or []):
            live.append({"pid": it[1], "state": "pending", "pos": i + 1})
        total = len(live)
    except Exception as e:
        online, live, total, err = False, [], 0, str(e)[:120]
    rows = []
    for x in live:
        e = by.get(x["pid"]) or {}
        rows.append({"pid": x["pid"], "state": x["state"], "pos": x["pos"],
                     "kind": e.get("kind") or "外部", "ep": e.get("ep") or "",
                     "shot": e.get("shot") or "", "at": e.get("at") or "",
                     "known": bool(e)})
    recent = sorted([x for x in reg if x.get("pid") not in {r["pid"] for r in rows}],
                    key=lambda x: x.get("at") or "", reverse=True)[:40]
    cnt = {"running": sum(1 for r in rows if r["state"] == "running"),
           "pending": sum(1 for r in rows if r["state"] == "pending"),
           "done": sum(1 for x in reg if x.get("state") == "success"),
           "failed": sum(1 for x in reg if x.get("state") == "failed")}
    out = {"online": online, "url": COMFY, "queue": rows, "recent": recent, "counts": cnt,
           "registered": len(reg)}
    if not online:
        out["error"] = err
    return out


def job_public(j):
    """给前端的视图：补一个已跑秒数，再带上 worker 写的进度快照。"""
    d = dict(j)
    d["t0"] = j.get("started") or j.get("created")
    d["queued_for"] = round((j.get("started") or time.time()) - j["created"], 1) if j["state"] in ("running", "queued") else 0
    d["progress"] = load_progress(j) or {}
    return d


def load_progress(job):
    if not job.get("ep"):
        return None
    fp = os.path.join(pdir(job["p"]), "状态", "进度_%s.json" % job["ep"])
    try:
        return json.load(open(fp, encoding="utf-8"))
    except Exception:
        return None


def worker_cmd(p, op, ep, shot, force):
    cmd = [sys.executable, os.path.join(HERE, "worker.py"), p, op, ep]
    if shot:
        cmd.append(shot)
    if force:
        cmd.append("--force")
    return cmd


def job_start(job):
    """把队列头作业拉起来。调用方需持有 JLOCK。"""
    p, op, ep, shot, force = job["p"], job["op"], job["ep"], job["shot"], job["force"]
    logdir = os.path.join(pdir(p), "日志")
    os.makedirs(logdir, exist_ok=True)
    logf = open(os.path.join(logdir, "worker.out"), "a", encoding="utf-8")
    logf.write(f"\n===== {job['id']} {op} {ep} {shot or ''} {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    logf.flush()
    try:
        proc = subprocess.Popen(worker_cmd(p, op, ep, shot, force), cwd=HERE, stdout=logf, stderr=logf,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:
        job["state"] = "failed"
        job["note"] = f"启动失败：{e}"
        job["ended"] = time.time()
        logf.close()
        return False
    PROCS[job["id"]] = (proc, logf)
    job.update(state="running", started=time.time(), pid=proc.pid)
    return True


def job_cancel(job):
    """取消一个排队或运行中的作业。调用方需持有 JLOCK。"""
    if job["state"] == "queued":
        job.update(state="cancelled", ended=time.time(), note="排队中取消")
        return True
    if job["state"] != "running":
        return False
    entry = PROCS.get(job["id"])
    pid = job.get("pid")
    try:
        subprocess.run([os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe"),
                        "/PID", str(pid), "/T", "/F"], capture_output=True,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass
    job.update(state="cancelled", ended=time.time(), note="人工取消")
    if entry:
        PROCS.pop(job["id"], None)
        try:
            entry[1].close()
        except Exception:
            pass
    return True


def scheduler():
    """单 GPU 串行调度：同一时刻只跑一个作业，跑完自动取下一个。"""
    while True:
        try:
            with JLOCK:
                dirty = False
                for jid, (proc, logf) in list(PROCS.items()):
                    rc = proc.poll()
                    if rc is None:
                        continue
                    j = find_job(jid)
                    if j and j["state"] == "running":
                        j["state"] = "done" if rc == 0 else "failed"
                        j["rc"] = rc
                        j["ended"] = time.time()
                        if rc != 0:
                            j["note"] = f"退出码 {rc}，详见日志/run.log"
                        dirty = True
                    PROCS.pop(jid, None)
                    try:
                        logf.close()
                    except Exception:
                        pass
                # 控制台重启后 PROCS 丢了：靠进程 pid + 进度文件把状态收回来，而不是一律算失败
                for j in list(JOBS):
                    if j.get("state") != "running" or j["id"] in PROCS:
                        continue
                    if pid_alive(j.get("pid") or 0):
                        continue
                    st = load_progress(j) or {}
                    stage = st.get("stage") or ""
                    if stage in ("done", "render-done"):
                        j["state"] = "done"
                        j["note"] = "进程结束，进度停在 %s" % (stage or "?")
                    else:
                        j["state"] = "failed"
                        j["note"] = ("进程已退出，进度停在 %s%s；再点一次同一操作即可续跑"
                                     % (stage or "?", ("（%s）" % st["shot"]) if st.get("shot") else ""))
                    j["ended"] = time.time()
                    dirty = True
                if not running_job():
                    q = queued_jobs()
                    if q:
                        dirty = True
                        if not job_start(q[0]):
                            dirty = True
                if dirty:
                    save_jobs()
        except Exception as e:
            print("[scheduler]", e, flush=True)
        time.sleep(1)



def pdir(p):
    return os.path.join(PROJ_ROOT, p)


def list_projects():
    if not os.path.isdir(PROJ_ROOT):
        return []
    out = []
    for d in sorted(os.listdir(PROJ_ROOT)):
        fp = os.path.join(PROJ_ROOT, d, "project.json")
        if os.path.isdir(os.path.join(PROJ_ROOT, d)):
            meta = json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {"id": d, "title": d}
            meta["id"] = d
            out.append(meta)
    return out


def _prop_alias(p):
    """道具名 -> 画面描述里的别名列表（取 versions.json 里登记的 aliases）。"""
    vfp = os.path.join(pdir(p), "资产", "versions.json")
    if not os.path.exists(vfp):
        return {}
    try:
        ver = json.load(open(vfp, encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for k, v in (ver.get("道具") or {}).items():
        out[k] = v.get("aliases") or [k]
    return out


def vs_entries(p):
    """视觉设定里的条目 -> [("人物"|"造型"|"场景"|"道具", 名字)]，供资产库无图时先列出条目。"""
    fp = os.path.join(pdir(p), "项目设定", "视觉设定.md")
    out = []
    if not os.path.exists(fp):
        return out
    km = {"人物": "人物", "造型": "造型", "地点": "场景", "道具": "道具"}
    for ln in open(fp, encoding="utf-8"):
        m = re.match(r"^##\s+(人物|造型|地点|道具)\s*·\s*(.+?)\s*$", ln)
        if m and (km[m.group(1)], m.group(2)) not in out:
            out.append((km[m.group(1)], m.group(2)))
    return out


def refs_index(p):
    """一次性扫描全部首帧表，返回 name -> 引用镜头列表（人物/场景看 refs，道具看别名+refs）。"""
    idx = {}
    d = os.path.join(pdir(p), "镜头")
    if not os.path.isdir(d):
        return idx
    pa = _prop_alias(p)
    for f in sorted(os.listdir(d)):
        if not f.startswith("首帧表_") or not f.endswith(".json"):
            continue
        ep = "E" + f[len("首帧表_") + 1:len("首帧表_") + 3]
        try:
            sp = json.load(open(os.path.join(d, f), encoding="utf-8"))
        except Exception:
            continue
        for s in sp.get("shots", []):
            fr = s.get("frame") or ""
            hit = s.get("refs") or []
            for nm in hit:
                idx.setdefault(nm, []).append({"ep": ep, "shot": s.get("name"), "refs": "refs"})
            for nm, als in pa.items():
                if nm in hit:
                    continue
                if any(a in fr for a in als):
                    idx.setdefault(nm, []).append({"ep": ep, "shot": s.get("name"), "refs": "frame"})
            for who, style in (s.get("looks") or {}).items():
                rec = {"ep": ep, "shot": s.get("name"), "refs": "looks"}
                idx.setdefault(f"{who}·{style}", []).append(rec)
                short = who.split("（")[0]
                if short != who:
                    idx.setdefault(f"{short}·{style}", []).append(rec)
    return idx


def asset_refs(p, kind, nm):
    """单个资产的引用镜头（走同一套索引，兼容 _定妆底图 命名）。"""
    rdx = refs_index(p)
    if nm in rdx:
        return rdx[nm]
    return rdx.get(nm.replace("_定妆底图", ""), [])


def asset_file(p, kind, nm):
    """资产条目 -> 图片绝对路径。造型和它的角色共用 资产/人物/，文件名 角色_造型.png。"""
    nm = os.path.splitext(os.path.basename(str(nm or "")))[0]
    if kind == "造型" and "·" in nm:
        who, _, look = nm.partition("·")
        return os.path.join(pdir(p), "资产", "人物", "%s_%s.png" % (who, look))
    return os.path.join(pdir(p), "资产", kind, nm + ".png")


def prompt_payload(p, kind, nm):
    """详情页要的三件：自动拼装版、手工改写版、实际会用哪一版。"""
    import asset_gen as AG
    auto = ""
    try:
        auto = AG.build_prompt(p, kind, nm, use_override=False)
    except Exception as e:
        auto = "（自动拼装失败：%s）" % e
    ov = AG.prompt_get(p, kind, nm)
    use = ov or auto
    return {"ok": True, "kind": kind, "name": nm, "auto": auto, "override": ov,
            "prompt": use, "edited": bool(ov), "chars": len(use)}


def norm_ep(ep):
    """EP001 -> E01；其它原样返回（剧本目录仍按 EP001，只在镜头/产出侧用）"""
    m = re.match(r"^EP0*(\d+)$", str(ep or ""), re.I)
    return "E%02d" % int(m.group(1)) if m else ep


def shots_meta(p, ep):
    ep = norm_ep(ep)
    spec = os.path.join(pdir(p), "镜头", f"首帧表_{ep}.json")
    if os.path.exists(spec):
        d = json.load(open(spec, encoding="utf-8"))
        out = []
        for s in d["shots"]:
            x = dict(s)          # 全字段透传：refs/looks/anchors/handoff/continuity_en/seed/plan 前端都要用
            x.setdefault("len", 124)
            x.setdefault("line", "")
            x.setdefault("frame", "")
            x.setdefault("motion", "")
            out.append(x)
        return out
    sp = os.path.join(pdir(p), "镜头", f"shots_{ep}.json")
    if os.path.exists(sp):
        d = json.load(open(sp, encoding="utf-8"))
        return [{"name": s["name"], "len": 124, "line": "", "frame": "", "motion": s["prompt"]} for s in d["shots"]]
    return []


def script_corpus(p, ep=None, text=None):
    """把全剧正稿读成 {E01: 文本}；当前集若传了草稿，用草稿覆盖，保证跨集伏笔按“眼前这版”算。"""
    d = os.path.join(pdir(p), "剧本")
    corpus = {}
    if not os.path.isdir(d):
        return corpus
    for name in sorted(os.listdir(d)):
        ed = os.path.join(d, name)
        if not os.path.isdir(ed) or not name.upper().startswith("EP"):
            continue
        try:
            epx = "E%02d" % int(name[2:])
        except Exception:
            continue
        docs = [x[:-3] for x in sorted(os.listdir(ed)) if x.lower().endswith(".md") and x != "视觉设定.md"]
        doc = "剧本_v2" if "剧本_v2.md" in [x + ".md" for x in docs] else ("剧本" if "剧本" in docs else (docs[0] if docs else ""))
        if not doc:
            continue
        try:
            txt, _ = SE.read_text(p, epx, doc)
            corpus[epx] = txt
        except Exception:
            continue
    if ep and text is not None:
        corpus[ep] = text
    return corpus


HERE = os.path.dirname(os.path.abspath(__file__))


def pacing_cfg():
    fp = os.path.join(HERE, "节奏配方.json")
    try:
        return json.load(open(fp, encoding="utf-8"))
    except Exception:
        return {"默认": "快", "presets": {"快": {"avg_shot_sec": [2.2, 3.6], "shots": [18, 24], "max_shot_sec": 4.5,
                                                  "cps_min": 3.2, "ep_sec": [70, 95], "allowed_lens": [56, 73, 90, 107]}}}


def _line_chars(x):
    x = re.sub(r"^[^：:]{1,8}[：:]", "", x or "")
    return len(re.sub(r"[\s，。！？、,.!?'\"“”]", "", x))


def pacing_stats(p, ep, preset):
    cfg = pacing_cfg()
    pre = (cfg.get("presets") or {}).get(preset) or {}
    spec = os.path.join(pdir(p), "镜头", f"首帧表_{ep}.json")
    if not os.path.exists(spec):
        return {"error": "没有这一集的首帧表", "presets": list((cfg.get("presets") or {}).keys()),
                "default": cfg.get("默认"), "beats": cfg.get("beats") or [], "说明": cfg.get("说明", "")}
    d = json.load(open(spec, encoding="utf-8"))
    ss = d.get("shots", [])
    lens = [int(x.get("len", 124)) for x in ss]
    secs = [round(v / 24, 2) for v in lens]
    total = round(sum(lens) / 24, 2)
    chars = sum(_line_chars(x.get("line")) for x in ss)
    max_i = max(range(len(secs)), key=lambda i: secs[i]) if secs else 0
    max_shot = {"name": ss[max_i]["name"], "sec": secs[max_i]} if secs else None
    over = [{"name": ss[i]["name"], "sec": secs[i]} for i in range(len(secs))
            if pre.get("max_shot_sec") and secs[i] > pre["max_shot_sec"]]
    non_grid = [ss[i]["name"] for i in range(len(lens))
                if pre.get("allowed_lens") and lens[i] not in pre["allowed_lens"]]
    st = {
        "shots": len(ss), "seconds": total,
        "avg_shot": round(total / len(ss), 2) if ss else 0,
        "min_shot": min(secs) if secs else 0, "max_shot": max_shot,
        "line_chars": chars, "chars_per_sec": round(chars / total, 2) if total else 0,
        "silent_shots": sum(1 for x in ss if not (x.get("line") or "").strip()),
        "first_shot_sec": secs[0] if secs else 0,
        "first_has_line": bool(ss and (ss[0].get("line") or "").strip()),
    }
    reasons, status = [], "ok"
    if pre:
        lo, hi = pre["avg_shot_sec"]
        if st["avg_shot"] > hi:
            status, _ = "slow", reasons.append(f"平均镜长 {st['avg_shot']}s，超出 {preset} 档上限 {hi}s")
        elif st["avg_shot"] < lo:
            status = "fast"
            reasons.append(f"平均镜长 {st['avg_shot']}s，低于 {preset} 档下限 {lo}s")
        if over:
            reasons.append(f"{len(over)} 个镜头超过 {pre['max_shot_sec']}s：" + "、".join(f"{o['name']}({o['sec']}s)" for o in over[:6]))
        if st["shots"] < pre["shots"][0] or st["shots"] > pre["shots"][1]:
            reasons.append(f"镜数 {st['shots']}，{preset} 档建议 {pre['shots'][0]}–{pre['shots'][1]}")
        if st["chars_per_sec"] < pre["cps_min"]:
            reasons.append(f"台词密度 {st['chars_per_sec']} 字/秒，低于 {pre['cps_min']}")
        if not st["first_has_line"]:
            reasons.append("开场首镜没有台词，前 3 秒钩子偏弱")
        if non_grid:
            reasons.append(f"{len(non_grid)} 个镜头时长不在 {preset} 档常用档位（{pre['allowed_lens']}）")
    return {"ep": ep, "preset": preset, "presets": list((cfg.get("presets") or {}).keys()),
            "default": cfg.get("默认"), "preset_desc": pre.get("说明", ""),
            "stats": st, "status": status, "reasons": reasons,
            "beats": cfg.get("beats") or [], "说明": cfg.get("说明", ""),
            "writing": cfg.get("写作口径") or []}


def episode_ids(p):
    d = os.path.join(pdir(p), "镜头")
    if not os.path.isdir(d):
        return []
    ids = set()
    for f in os.listdir(d):
        m = re.fullmatch(r"(?:shots|首帧表)_(E\d\d)\.json", f)
        if m:
            ids.add(m.group(1))
    return sorted(ids)


def file_state(p, ep):
    st = {}
    fp = os.path.join(pdir(p), "状态", "state.json")
    if os.path.exists(fp):
        st = json.load(open(fp, encoding="utf-8")).get("shots", {})
    return st


def review_load(p):
    fp = os.path.join(pdir(p), "状态", "review.json")
    if not os.path.exists(fp):
        return {}
    try:
        return json.load(open(fp, encoding="utf-8"))
    except Exception:
        return {}


def review_save(p, data):
    os.makedirs(os.path.join(pdir(p), "状态"), exist_ok=True)
    fp = os.path.join(pdir(p), "状态", "review.json")
    json.dump(data, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def gate(p, ep):
    """整集正式档的准入：通过率达标且没有待处理的退回。"""
    shots = shots_meta(p, ep)
    rv = review_load(p)
    acc = sum(1 for s in shots if rv.get(s["name"], {}).get("state") == "accepted")
    rej = [s["name"] for s in shots if rv.get(s["name"], {}).get("state") == "rejected"]
    ratio = float(CFG.get("gate", {}).get("final_accept_ratio", 0.8))
    need = int(-(-len(shots) * ratio // 1)) if shots else 0
    return {"shots": len(shots), "accepted": acc, "rejected": rej, "need": need,
            "ratio": ratio, "ok": bool(shots) and acc >= need and not rej}


def media_url(p, rel):
    return "/media?p=" + urllib.parse.quote(p) + "&f=" + urllib.parse.quote(rel.replace("\\", "/"))


VIDEO_FOLDERS = [("final", "正式"), ("preview", "预览"), ("multi", "多角色"), ("link", "衔接"), ("hero", "精修")]


def shot_media(p, ep, shot):
    """分镜详情用：图片与各档视频各自是怎么生成出来的（工作流 / 主模型 / 时间）。
    图片只认首帧（Qwen Image 2.1），视频按配方档位逐档列，已有的才返回。"""
    out = {"image": [], "video": []}
    rel = os.path.join("镜头", "首帧", "首帧_%s.png" % shot)
    fp = os.path.join(pdir(p), rel)
    if os.path.exists(fp):
        try:
            import frame_engine as FE
            w, h = FE.SIZE
            mdl, clip = FE.UNET, FE.CLIP
        except Exception:
            w, h, mdl, clip = 768, 1344, "qwen_image_2.1_int8_convrot.safetensors", ""
        out["image"].append({
            "kind": "首帧",
            "workflow": "首帧静帧 · Qwen Image 2.1（9 步采样 · resolution 1024 · 去重 + 锁句）",
            "model": os.path.basename(mdl),
            "aux": os.path.basename(clip) if clip else "",
            "size": "%s×%s" % (w, h),
            "at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp))),
            "mb": round(os.path.getsize(fp) / 1048576.0, 2),
            "url": media_url(p, rel),
            "file": rel,
        })
    fp_idx = os.path.join(pdir(p), "状态", "指纹.json")
    fing = json.load(open(fp_idx, encoding="utf-8")) if os.path.exists(fp_idx) else {}
    recs = CFG.get("recipes") or {}
    for mode, folder in VIDEO_FOLDERS:
        rel = os.path.join("产出", folder, ep, shot + ".mp4")
        fp = os.path.join(pdir(p), rel)
        if not os.path.exists(fp):
            continue
        r = recs.get(mode) or {}
        # 时间用文件落盘时间（真实生成时刻）；指纹里的 at 是"计算指纹"的时刻，晚于出片，
        # 若指纹缺失也还有兜底。
        at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))
        out["video"].append({
            "kind": mode,
            "workflow": (r.get("label") or ("%s 档" % mode)),
            "model": os.path.basename(r.get("unet") or ""),
            "aux": os.path.basename(r.get("clip") or ""),
            "steps": r.get("steps"),
            "size": ("%s×%s" % (r.get("width"), r.get("height"))) if r.get("width") else "",
            "decode": r.get("decode") or "",
            "at": at,
            "mb": round(os.path.getsize(fp) / 1048576.0, 1),
            "url": media_url(p, rel),
            "file": rel,
        })
    return out


def media_delete(p, ep, shot, kind):
    """删某镜的首帧或某一档视频：不真删，移到 备份_删除/ 下，便于找回。"""
    if kind in ("frame", "首帧", "img"):
        rel = os.path.join("镜头", "首帧", "首帧_%s.png" % shot)
        bakdir = os.path.join(pdir(p), "镜头", "首帧", "备份_删除")
    else:
        folder = dict(VIDEO_FOLDERS).get(kind)
        if not folder:
            return False, "未知档位：%s" % kind
        rel = os.path.join("产出", folder, ep, shot + ".mp4")
        bakdir = os.path.join(pdir(p), "产出", "备份", "删除", folder, ep)
    fp = os.path.join(pdir(p), rel)
    if not os.path.exists(fp):
        return False, "文件已经不在了（可能刚被删过）"
    os.makedirs(bakdir, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    dst = os.path.join(bakdir, "%s_%s%s" % (shot, ts, os.path.splitext(fp)[1]))
    shutil.move(fp, dst)
    return True, os.path.relpath(dst, pdir(p))


def clear_tier(p, ep, kind):
    """整集（或全剧）清空某一档视频：不真删，整批移到 产出/备份/清空<档位>_<时间戳>/。
    清空预览时，连带把基于旧预览出的配音版、音效床、口型片一起归档，
    否则会留着旧音轨贴到新画面上。返回 (文件数, 备份相对路径, 错误)。"""
    folder = dict(VIDEO_FOLDERS).get(kind)
    if not folder:
        return 0, "", "未知档位：%s" % kind
    eps = [ep] if ep and ep != "ALL" else episode_ids(p)
    ts = time.strftime("%Y%m%d_%H%M%S")
    dest = os.path.join(pdir(p), "产出", "备份", "清空%s_%s" % (folder, ts))
    base = os.path.join(pdir(p), "产出")
    n = 0

    def take(fp):
        nonlocal n
        rel = os.path.relpath(fp, base)
        tgt = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(tgt), exist_ok=True)
        shutil.move(fp, tgt)
        n += 1

    for e in eps:
        d = os.path.join(base, folder, e)
        for fp in sorted(glob.glob(os.path.join(d, "*.mp4"))):
            take(fp)
        if kind == "preview":
            for fp in sorted(glob.glob(os.path.join(base, "配音", e, "*_Breeze.mp4"))):
                take(fp)
            for sub, pat in (("音轨分离", "*.wav"), ("口型", "*.mp4")):
                for fp in sorted(glob.glob(os.path.join(base, sub, e, pat))):
                    take(fp)
    return n, os.path.relpath(dest, pdir(p)), ""


# ---------------- 首帧生成（Qwen Image 2.1，本地 ComfyUI） ----------------
FRAME_LOCK = threading.Lock()
FRAME_TASKS = []          # 内存 + 状态/帧任务.json 落盘


def frame_tasks_path(p):
    return os.path.join(pdir(p), "状态", "帧任务.json")


def frame_tasks_load(p):
    fp = frame_tasks_path(p)
    tasks = []
    if os.path.exists(fp):
        try:
            tasks = json.load(open(fp, encoding="utf-8"))
        except Exception:
            tasks = []
    # 僵尸任务：控制台重启或作业被中断后，queued/running 会永远挂着，按超时判失败
    now = time.time()
    for r in tasks:
        if r.get("state") not in ("queued", "running"):
            continue
        try:
            t0 = time.mktime(time.strptime(r.get("at") or "", "%Y-%m-%d %H:%M:%S"))
        except Exception:
            t0 = now
        if now - t0 > 900:
            r["state"] = "failed"
            r["err"] = r.get("err") or "任务已中断（控制台重启或超时），可重新生成"
    return tasks


def frame_tasks_save(p, tasks=None):
    fp = frame_tasks_path(p)
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    try:
        keep = (tasks if tasks is not None else frame_tasks_load(p))[-240:]
        json.dump(keep, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception as e:
        print("[frame_tasks_save]", e, flush=True)


def frame_scope(p):
    return [x for x in frame_tasks_load(p)]


def frame_ref_files(p, refs):
    """refs 名字 -> 本地资产文件；实现只在 worker 里留一份（去重与角色标注都在那儿）。"""
    import worker as W
    return W.frame_ref_files(p, refs)


def lock_path(p):
    return os.path.join(pdir(p), "项目设定", "世界锁定.json")


def lock_of(p):
    try:
        return json.load(open(lock_path(p), encoding="utf-8"))
    except Exception:
        return None


def lock_prefix(p):
    """时代锚：与 worker.lock_head 同一实现（三档强度），避免两处口径漂移。"""
    try:
        import worker as W
        return W.lock_head(p)
    except Exception:
        pass
    L = lock_of(p)
    if not L:
        return ""
    anchor = (L.get("anchor_zh") or L.get("era") or "").strip()
    return "【时代】%s。" % anchor if anchor else ""


def era_hits(p, text):
    """文本越界词检查：命中禁用词算越界，ban_skip 先剔掉再判。"""
    L = lock_of(p)
    if not L or not text:
        return []
    for w in (L.get("ban_skip") or []):
        text = text.replace(w, "")
    return [w for w in (L.get("ban_zh") or []) if w in text]


def frame_prompt(shot, roles, p=None):
    """首帧提示词与 worker 同一实现：时代锁定 + 参考图逐个点名 + 单人/双人/空镜锁句。
    改口径只改 worker.frame_prompt 一处，界面里看到的文本就是真正送进模型的文本。"""
    import worker as W
    return W.frame_prompt(shot, roles, p)


def frame_worker(p, ep, shot, tid, prompt, seed):
    from frame_engine import generate
    with FRAME_LOCK:
        tasks = frame_tasks_load(p)
        rec = next((x for x in tasks if x.get("id") == tid), None)
        if not rec:
            return
        rec["state"] = "running"
        rec["started"] = time.strftime("%Y-%m-%d %H:%M:%S")
        frame_tasks_save(p, tasks)
        rel = os.path.join("镜头", "首帧", "候选", "首帧_%s_%s.png" % (shot, time.strftime("%Y%m%d_%H%M%S")))
        dst = os.path.join(pdir(p), rel)

        def log(msg):
            rec["last"] = msg
            frame_tasks_save(p, tasks)

        try:
            import worker as W
            with W.gpu_lock("首帧 %s %s" % (ep, shot)):
                ok, msg, sec = generate(rec["files"], prompt, dst, seed=seed,
                                        tag="%s_%s" % (ep, shot), on_log=log)
        except Exception as e:
            ok, msg, sec = False, "生成器异常：%s" % e, 0
        rec["sec"] = sec
        rec["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if ok and os.path.exists(dst):
            rec["state"] = "done"
            rec["file"] = rel.replace("\\", "/")
            rec["url"] = media_url(p, rel)
            rec["bytes"] = os.path.getsize(dst)
            if rec.get("auto"):
                official = os.path.join(pdir(p), "镜头", "首帧", f"首帧_{shot}.png")
                if not os.path.exists(official):
                    u, _ = frame_adopt(p, ep, shot, rec["file"])
                    if u:
                        rec["adopted"] = True
                        rec["official"] = u
        else:
            rec["state"] = "failed"
            rec["err"] = str(msg)[:300]
        frame_tasks_save(p, tasks)


def frame_submit(p, ep, shot, prompt=None, seed=0, auto=False):
    fp = os.path.join(pdir(p), "镜头", f"首帧表_{ep}.json")
    if not os.path.exists(fp):
        return None, "没有这一集的首帧表"
    d = json.load(open(fp, encoding="utf-8"))
    s = next((x for x in d.get("shots", []) if x.get("name") == shot), None)
    if not s:
        return None, "没有这个镜头"
    files, roles = frame_ref_files(p, s.get("refs") or [])
    if not files:
        return None, "这个镜头没挂素材，先在左侧选人物/场景"
    text = (prompt or "").strip() or frame_prompt(s, roles, p)
    seed = int(seed or 0) or random.SystemRandom().randrange(1, 2 ** 48)
    tid = "%s-%d" % (time.strftime("%m%d%H%M%S"), len(frame_tasks_load(p)) + 1)
    rec = {"id": tid, "p": p, "ep": ep, "shot": shot, "state": "queued",
           "prompt": text, "refs": s.get("refs") or [], "files": files, "roles": roles,
           "seed": seed, "auto": bool(auto),
           "at": time.strftime("%Y-%m-%d %H:%M:%S"), "last": "排队中"}
    tasks = frame_tasks_load(p)
    tasks.append(rec)
    os.makedirs(os.path.dirname(frame_tasks_path(p)), exist_ok=True)
    json.dump(tasks, open(frame_tasks_path(p), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    threading.Thread(target=frame_worker, args=(p, ep, shot, tid, text, seed), daemon=True).start()
    return rec, None


def frame_adopt(p, ep, shot, rel):
    cand_root = os.path.normpath(os.path.join(pdir(p), "镜头", "首帧", "候选"))
    src = os.path.normpath(os.path.join(pdir(p), rel or ""))
    if not src.startswith(cand_root) or not os.path.exists(src):
        return None, "候选图不存在"
    fr = os.path.join(pdir(p), "镜头", "首帧")
    os.makedirs(fr, exist_ok=True)
    dst = os.path.join(fr, f"首帧_{shot}.png")
    if os.path.exists(dst):
        hd = os.path.join(fr, "历史")
        os.makedirs(hd, exist_ok=True)
        shutil.copyfile(dst, os.path.join(hd, f"{shot}_{time.strftime('%Y%m%d_%H%M%S')}.png"))
    shutil.copyfile(src, dst)
    return media_url(p, os.path.join("镜头", "首帧", f"首帧_{shot}.png")), None


def pid_alive(pid):
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok and code.value == 259)
    except Exception:
        return False


def reap(p=None):
    """兜底：Popen 句柄丢失（例如控制台重启）但进程已死时，把作业标成失败。"""
    with JLOCK:
        rj = running_job(p)
        if rj and rj["id"] not in PROCS and not pid_alive(rj.get("pid") or 0):
            rj.update(state="failed", ended=time.time(), note="进程已退出（未捕获退出码）")
            save_jobs()


def build_overview(p):
    reap(p)
    meta = {}
    fp = os.path.join(pdir(p), "project.json")
    if os.path.exists(fp):
        meta = json.load(open(fp, encoding="utf-8"))
    st = file_state(p, None)
    eps = []
    for ep in episode_ids(p):
        ss = shots_meta(p, ep)
        pre = sum(1 for s in ss if os.path.exists(os.path.join(pdir(p), "产出", "预览", ep, s["name"] + ".mp4")))
        fin = sum(1 for s in ss if os.path.exists(os.path.join(pdir(p), "产出", "正式", ep, s["name"] + ".mp4")))
        frames = sum(1 for s in ss if os.path.exists(os.path.join(pdir(p), "镜头", "首帧", f"首帧_{s['name']}.png")))
        vo = len([f for f in os.listdir(os.path.join(pdir(p), "产出", "配音", ep))
                  if f.endswith(".mp4")]) if os.path.isdir(os.path.join(pdir(p), "产出", "配音", ep)) else 0
        ff_ = os.path.join(pdir(p), "产出", "成片", f"{ep}_正式.mp4")
        ffp_ = os.path.join(pdir(p), "产出", "成片", f"{ep}_预览.mp4")
        mfp = os.path.join(pdir(p), "产出", "交付", ep, "manifest.json")
        man = {}
        if os.path.exists(mfp):
            try:
                man = json.load(open(mfp, encoding="utf-8"))
            except Exception:
                man = {}
        afp = os.path.join(pdir(p), "状态", f"asr_{ep}.json")
        asrm = json.load(open(afp, encoding="utf-8")).get("summary", {}) if os.path.exists(afp) else {}
        cfp = os.path.join(pdir(p), "状态", f"cost_{ep}.json")
        cost = json.load(open(cfp, encoding="utf-8")) if os.path.exists(cfp) else {}
        burn_ok = os.path.exists(os.path.join(pdir(p), "产出", "成片", f"{ep}_预览_字幕版.mp4")) or \
            os.path.exists(os.path.join(pdir(p), "产出", "成片", f"{ep}_正式_字幕版.mp4"))
        epscript_dir = "EP" + ep[1:].rjust(3, "0")
        script = os.path.exists(os.path.join(pdir(p), "剧本", epscript_dir, "剧本.md")) or \
                 os.path.exists(os.path.join(pdir(p), "剧本", ep, "剧本.md"))
        g = gate(p, ep)
        eps.append({"ep": ep, "shots": len(ss), "frames": frames, "preview": pre, "final": fin, "vo": vo,
                    "sec": round(sum(s.get("len", 124) for s in ss) / 24.0, 1),
                    "preview_sec": round(sum(s.get("len", 124) for s in ss
                                            if os.path.exists(os.path.join(pdir(p), "产出", "预览", ep, s["name"] + ".mp4"))) / 24.0, 1),
                    "accepted": g["accepted"], "gate_ok": g["ok"],
                    "script": script, "qc": os.path.exists(os.path.join(pdir(p), "产出", "质检", f"{ep}.json")),
                    "film": os.path.exists(ff_), "film_sec": round(dur(ff_), 1) if os.path.exists(ff_) else 0,
                    "film_preview": os.path.exists(ffp_),
                    "deliver": bool(man), "deliver_sec": man.get("video", {}).get("sec", 0),
                    "deliver_cues": man.get("subtitle_cues", 0),
                    "asr_ok": asrm.get("ok", 0), "asr_checked": asrm.get("checked", 0),
                    "cost_min": cost.get("total_min", 0), "cost_attempts": cost.get("total_attempts", 0),
                    "burn": burn_ok})
    vsc = {}
    vsk = set()
    for kind, _nm in vs_entries(p):
        vsc[kind] = vsc.get(kind, 0) + 1
        vsk.add((kind, _nm))

    def _imgs(sub):
        d = os.path.join(pdir(p), "资产", sub)
        return [f for f in os.listdir(d) if f.lower().endswith((".png", ".jpg", ".jpeg"))] if os.path.isdir(d) else []
    _pf = _imgs("人物")
    _looks = 0
    for f in _pf:                       # 造型图和角色同目录，按视觉设定认领
        nm = os.path.splitext(f)[0]
        if "_" in nm:
            who, _, look = nm.partition("_")
            if ("造型", who + "·" + look) in vsk:
                _looks += 1
    assets_img = {"人物": len(_pf) - _looks, "造型": _looks,
                  "场景": len(_imgs("场景")), "道具": len(_imgs("道具"))}
    # 有定妆图按图数，没有图时按视觉设定条目数——保证“这个项目要多少角色/场景/造型”看得见
    assets = {k: max(assets_img.get(k, 0), vsc.get(k, 0)) for k in ("人物", "造型", "场景", "道具")}
    total = sum(e["shots"] for e in eps)
    done = {k: sum(e[k] for e in eps) for k in ("frames", "preview", "final")}
    return {"project": meta, "episodes": eps, "total_shots": total, "assets": assets,
            "assets_img": assets_img,
            "preview_done": done["preview"], "final_done": done["final"], "frames_done": done["frames"],
            "totals": {"shots": total, "frames": {"done": done["frames"], "left": total - done["frames"]},
                       "preview": {"done": done["preview"], "left": total - done["preview"]},
                       "final": {"done": done["final"], "left": total - done["final"]},
                       "eps_ready": {k: sum(1 for e in eps if e["shots"] and e[k] >= e["shots"]) for k in ("frames", "preview", "final")},
                       "eps_episodes": len([e for e in eps if e["shots"]])},
            "films": sum(1 for e in eps if e["film"]), "running": (lambda r: job_public(r) if r else None)(running_job(p)),
            "queue": len(queued_jobs(p)),
            "recipes": {k: {kk: vv for kk, vv in v.items() if kk not in ("unet", "lora", "clip", "vae")} for k, v in CFG["recipes"].items()}}


def dur(path):
    r = subprocess.run([CFG["ffmpeg"], "-hide_banner", "-i", path], capture_output=True,
                       encoding="utf-8", errors="ignore",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = r.stderr or ""
    m = re.search(r"Duration: (\d+):(\d+):(\d+\.\d+)", out)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0


def _trailer_ep(p, ep):
    fp = os.path.join(pdir(p), "镜头", "首帧表_%s.json" % ep)
    if not os.path.exists(fp):
        return False
    try:
        d = json.load(open(fp, encoding="utf-8"))
    except Exception:
        return False
    return "预告" in (d.get("note") or "") or "trailer" in str(d.get("version") or "")


def _stitch_meta(out, base):
    """拼合产物旁边的 json（集级 E01_正式.json、全剧 全剧_预览.json）；没有就返回 {}。"""
    try:
        return json.load(open(os.path.join(out, base + ".json"), encoding="utf-8"))
    except Exception:
        return {}


def stitch_state(p):
    """拼合面板：每集预览/成片是否就绪、全剧整片是否已有。"""
    out = os.path.join(pdir(p), "产出", "成片")
    rows = []
    for e in episode_ids(p):
        pv = os.path.join(out, "%s_预览.mp4" % e)
        fn = os.path.join(out, "%s_正式.mp4" % e)
        has_p = os.path.exists(pv) and os.path.getsize(pv) > 10000
        has_f = os.path.exists(fn) and os.path.getsize(fn) > 10000
        rows.append({"ep": e, "trailer": _trailer_ep(p, e),
                     "preview": has_p, "final": has_f,
                     "preview_sec": round(dur(pv), 1) if has_p else 0,
                     "final_sec": round(dur(fn), 1) if has_f else 0,
                     "preview_meta": _stitch_meta(out, "%s_预览" % e) if has_p else {},
                     "final_meta": _stitch_meta(out, "%s_正式" % e) if has_f else {}})
    main = [r for r in rows if not r["trailer"]]
    ap, af = os.path.join(out, "全剧_预览.mp4"), os.path.join(out, "全剧_正式.mp4")
    return {"ok": True, "eps": rows, "main_total": len(main),
            "preview_ready": sum(1 for r in main if r["preview"]),
            "final_ready": sum(1 for r in main if r["final"]),
            "missing_preview": [r["ep"] for r in main if not r["preview"]],
            "missing_final": [r["ep"] for r in main if not r["final"]],
            "film_preview": media_url(p, os.path.join("产出", "成片", "全剧_预览.mp4")) if os.path.exists(ap) else "",
            "film_final": media_url(p, os.path.join("产出", "成片", "全剧_正式.mp4")) if os.path.exists(af) else "",
            "film_preview_sec": round(dur(ap), 1) if os.path.exists(ap) else 0,
            "film_final_sec": round(dur(af), 1) if os.path.exists(af) else 0,
            "film_preview_meta": _stitch_meta(out, "全剧_预览"),
            "film_final_meta": _stitch_meta(out, "全剧_正式")}


STITCH_LOCK = threading.Lock()
STITCH_BUSY = {}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        p = q.get("p", [""])[0]
        if u.path == "/":
            fp = os.path.join(HERE, "index.html")
            body = open(fp, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/projects":
            return self.send_json(list_projects())
        if u.path == "/api/overview":
            return self.send_json(build_overview(p))
        if u.path == "/api/ep":
            ep = norm_ep(q.get("ep", ["E01"])[0])
            ss = shots_meta(p, ep)
            rv = review_load(p)
            import worker as W
            for s in ss:
                for mode, folder in (("preview", "预览"), ("final", "正式")):
                    rel = os.path.join("产出", folder, ep, s["name"] + ".mp4")
                    s[mode] = media_url(p, rel) if os.path.exists(os.path.join(pdir(p), rel)) else None
                    s[mode + "_at"] = round(os.path.getmtime(os.path.join(pdir(p), rel))) if s[mode] else None
                    try:
                        s[mode + "_stale"], s[mode + "_why"] = W.shot_stale(p, ep, s, mode)
                    except Exception:
                        s[mode + "_stale"], s[mode + "_why"] = "unknown", ""
                fr = os.path.join("镜头", "首帧", f"首帧_{s['name']}.png")
                s["first"] = media_url(p, fr) if os.path.exists(os.path.join(pdir(p), fr)) else None
                r = rv.get(s["name"], {})
                s["review"] = r.get("state")
                s["review_at"] = r.get("at")
                s["review_note"] = r.get("note", "")
            film = os.path.join(pdir(p), "产出", "成片", f"{ep}_正式.mp4")
            pc = CFG.get("speech_pace") or {}
            cps = float(pc.get("cps", 5.0)) or 5.0
            for s in ss:
                t = re.sub(r"[，。？！、,?!…—\s“”\"'‘’]", "", s.get("line") or "")
                s["line_sec"] = round(len(t) / cps, 1) if t else 0
                s["line_n"] = len(t)
                s["line_over"] = bool(len(t) and s["line_sec"] > s["len"] / 24.0 - 0.35)
            L = lock_of(p)
            era = {"lock": (L or {}).get("era"), "tone": (L or {}).get("tone"),
                   "shots": {s["name"]: era_hits(p, " ".join([s.get("frame") or "", s.get("motion") or "", s.get("line") or ""]))
                             for s in ss}}
            era["bad"] = sorted(k for k, v in era["shots"].items() if v)
            pf = os.path.join(pdir(p), "状态", f"进度_{ep}.json")
            progress = json.load(open(pf, encoding="utf-8")) if os.path.exists(pf) else {}
            stale = sorted(s["name"] for s in ss if s.get("final_stale") == "stale")
            return self.send_json({"ep": ep, "shots": ss, "gate": gate(p, ep), "era": era,
                                   "progress": progress, "stale": stale,
                                   "pace": {"cps": cps, "max_line_sec": pc.get("max_line_sec", 5.0),
                                            "over": [s["name"] for s in ss if s["line_over"]]},
                                   "film": media_url(p, os.path.join("产出", "成片", f"{ep}_正式.mp4")) if os.path.exists(film) else None})
        if u.path == "/api/lock":
            L = lock_of(p)
            if not L:
                return self.send_json({"lock": None, "error": "这个项目还没有 项目设定/世界锁定.json"})
            return self.send_json({"lock": L, "prefix": lock_prefix(p)})
        if u.path == "/api/recipes":
            return self.send_json(CFG["recipes"])
        if u.path == "/api/schemes":
            # 分镜视频方案注册表：P01..P06（预览）/ F01..F06（正式）
            f = os.path.join(HERE, "方案注册表.json")
            if not os.path.exists(f):
                return self.send_json({"error": "没有 方案注册表.json"}, 404)
            with open(f, encoding="utf-8") as fh:
                return self.send_json(json.load(fh))
        if u.path == "/api/sysinfo":
            # 系统信息：电脑 / ComfyUI / 图像 / 视频档位 / 配音 / 依赖模型，版本号取自 方案注册表.json
            import sysinfo as SI
            return self.send_json(SI.collect(p or "project1"))
        if u.path == "/api/voice":
            # 试听：按当前音色表把这一镜的台词合成为一条 wav（不含画面、不含背景）
            ep, shot = q.get("ep", ["E01"])[0], q.get("shot", [""])[0]
            row = next((s for s in shots_meta(p, ep) if s["name"] == shot), None)
            if not row:
                return self.send_json({"error": "没有这个镜头"}, 404)
            if not row["line"].strip():
                return self.send_json({"error": "这一镜没有台词"}, 400)
            out = os.path.join(pdir(p), "产出", "配音", "试听", f"{ep}_{shot}.wav")
            os.makedirs(os.path.dirname(out), exist_ok=True)
            try:
                import worker as W
                W.CFG = json.load(open(os.path.join(HERE, "recipes.json"), encoding="utf-8"))  # 改完音色表即时生效
                W.dub_track(row["line"], max(row["len"] / 24, 1.0), out)
            except Exception as e:
                return self.send_json({"error": "配音失败：" + str(e)}, 500)
            return self.send_json({"url": media_url(p, os.path.relpath(out, pdir(p))) + "&t=" + str(int(time.time())),
                                   "line": row["line"]})
        if u.path == "/api/casting":
            return self.send_json({"voices": CFG.get("voices", {})})
        if u.path == "/api/log":
            fp = os.path.join(pdir(p), "日志", "run.log")
            txt = open(fp, encoding="utf-8", errors="ignore").read().splitlines()[-60:] if os.path.exists(fp) else []
            return self.send_json({"lines": txt})
        if u.path == "/api/jobs":
            pp = q.get("p", [""])[0]
            with JLOCK:
                rows = [job_public(j) for j in reversed(JOBS)]
                if pp:
                    rows = [r for r in rows if r["p"] == pp]
                rj = running_job(pp or None)
                return self.send_json({"jobs": rows[:60], "running": job_public(rj) if rj else None,
                                       "queued": len(queued_jobs(pp or None))})
        if u.path == "/api/stitch":
            pp = q.get("p", [""])[0]
            if not pp:
                return self.send_json({"ok": False, "error": "缺少项目"}, 400)
            d = stitch_state(pp)
            d["busy"] = {k: v for k, v in STITCH_BUSY.items() if v}
            return self.send_json(d)
        if u.path == "/api/qc":
            ep = q.get("ep", ["E01"])[0]
            fp = os.path.join(pdir(p), "产出", "质检", f"{ep}.json")
            return self.send_json(json.load(open(fp, encoding="utf-8")) if os.path.exists(fp) else {"shots": []})
        if u.path == "/api/looks":
            import assets as A
            p = q.get("p", ["project1"])[0]
            kind = q.get("kind", ["人物"])[0]
            name = q.get("name", [""])[0]
            if kind == "造型" and "·" in name:      # 造型和它的角色共用 人物 索引
                name, kind = name.partition("·")[0], "人物"
            idx = A.load_index(p)
            entry = (idx.get(kind) or {}).get(name) or {}
            looks = []
            for l in entry.get("looks") or []:
                fp = os.path.join(pdir(p), "资产", kind, l.get("file") or "")
                looks.append(dict(l, exists=os.path.exists(fp), url=media_url(p, os.path.join("资产", kind, l.get("file") or "")) if os.path.exists(fp) else ""))
            return self.send_json({"kind": kind, "name": name, "default": entry.get("default", ""), "looks": looks})
        if u.path == "/api/assets":
            vfp = os.path.join(pdir(p), "资产", "versions.json")
            ver = json.load(open(vfp, encoding="utf-8")) if os.path.exists(vfp) else {}
            rows = []
            sidx = {}
            vsk = {(k, n) for k, n in vs_entries(p)}
            for sub in ("人物", "场景", "道具"):
                d = os.path.join(pdir(p), "资产", sub)
                if os.path.isdir(d):
                    for f in sorted(os.listdir(d)):
                        if f.lower().endswith((".png", ".jpg", ".jpeg")):
                            nm = os.path.splitext(f)[0]
                            kind, disp = sub, nm
                            if sub == "人物" and "_" in nm:      # 造型图和角色共目录，按视觉设定认领
                                who, _, look = nm.partition("_")
                                if ("造型", who + "·" + look) in vsk:
                                    kind, disp = "造型", who + "·" + look
                            r = (ver.get(kind) or {}).get(disp) or {}
                            rows.append({"kind": kind, "name": disp + ".png",
                                         "url": media_url(p, os.path.join("资产", sub, f)),
                                         "version": r.get("current", ""), "versions": len(r.get("versions", [])),
                                         "sha1": (r.get("versions") or [{}])[-1].get("sha1", "")})
                            sidx[disp] = len(rows) - 1
            rdx = refs_index(p)
            for r in rows:
                nm2 = os.path.splitext(r["name"])[0]
                key = nm2 if nm2 in rdx else nm2.replace("_定妆底图", "")
                r["used"] = len(rdx.get(key, []))
                r["has_image"] = True
            # 无定妆图时先按视觉设定条目列出，保证资产库能看到全剧要用的角色/场景/道具
            have = {(r["kind"], os.path.splitext(r["name"])[0]) for r in rows}
            for kind, nm in vs_entries(p):
                if (kind, nm) in have:
                    continue
                rows.append({"kind": kind, "name": nm + ".png", "url": "",
                             "version": "", "versions": 0, "sha1": "", "has_image": False,
                             "used": len(rdx.get(nm, []))})
                sidx[nm] = len(rows) - 1
            # 群演卡也要在资产库里可见：没有定妆图，但能看、能改、能看到用了多少镜
            import refcheck as R
            gcards = (R.gc_load(p).get("cards") or {})
            if gcards:
                gused = {}
                for _e, _s in R.all_shots(p):
                    blob = ((_s.get("frame") or "") + (_s.get("motion") or "") + "、"
                            + "、".join(str(x) for x in (_s.get("refs") or [])))
                    for _nm, _c in gcards.items():
                        keys = [_nm] + [str(a) for a in (_c.get("aliases") or [])]
                        if any(k and k in blob for k in keys):
                            gused[_nm] = gused.get(_nm, 0) + 1
                for _nm, _c in gcards.items():
                    rows.append({"kind": "群演", "name": _nm, "url": "", "version": "文字卡",
                                 "versions": 0, "sha1": "", "has_image": False, "is_card": True,
                                 "used": gused.get(_nm, 0),
                                 "desc": " / ".join(x for x in (_c.get("look"), _c.get("note"),
                                                                ("%s 人" % _c["count"]) if _c.get("count") else "")
                                                    if x),
                                 "card": _c})
            return self.send_json({"assets": rows, "index": sidx})
        if u.path == "/api/refs_audit":
            # 分镜资产解析校验：全剧或单集跑一遍，产出「解析不到的名字 + 出现镜数」
            import refcheck as R
            if not p:
                return self.send_json({"error": "缺少 p"}, 400)
            ep = norm_ep(q.get("ep", [""])[0]) if q.get("ep", [""])[0] else ""
            eps = [ep] if ep else None
            try:
                rep = R.audit(p, eps=eps, write=not ep)   # 单集只看不落盘，免得冲掉全剧报告
            except Exception as e:
                return self.send_json({"error": "校验失败：" + str(e)}, 500)
            rep["md"] = R.audit_md(rep)
            rep["md_url"] = media_url(p, os.path.join("状态", "refs校验.md")) if os.path.exists(
                os.path.join(pdir(p), "状态", "refs校验.md")) else ""
            return self.send_json(rep)
        if u.path == "/api/groupcast":
            # 群演卡列表 + 每张卡实际被多少镜用到
            import refcheck as R
            if not p:
                return self.send_json({"error": "缺少 p"}, 400)
            d = R.gc_load(p)
            used = {}
            for ep_, s in R.all_shots(p):
                blob = (s.get("frame") or "") + (s.get("motion") or "") + "、" + "、".join(
                    str(x) for x in (s.get("refs") or []))
                for nm, c in (d.get("cards") or {}).items():
                    keys = [nm] + [str(a) for a in (c.get("aliases") or [])]
                    if any(k and k in blob for k in keys):
                        used[nm] = used.get(nm, 0) + 1
            rows = []
            for nm, c in (d.get("cards") or {}).items():
                rows.append(dict(c, name=nm, used=used.get(nm, 0)))
            rows.sort(key=lambda r: -r["used"])
            return self.send_json({"cards": rows})
        if u.path == "/api/stages":
            # 阶段表：一段一套造型 + 覆盖检查（哪个角色哪一段没造型）
            import assets as A
            import refcheck as R
            if not p:
                return self.send_json({"error": "缺少 p"}, 400)
            st = A.load_stages(p)
            idx = A.load_index(p)
            people = dict(idx.get("人物") or {})
            looks = {}
            for who, e in people.items():
                ls = [l.get("id") for l in (e.get("looks") or [])
                      if l.get("file") != e.get("default")]
                if ls:
                    looks[who] = ls
            eps_all = ["E%02d" % i for i in range(1, 41)]
            rows = R.all_shots(p)
            warn = []
            for s in st.get("stages") or []:
                seg = [x for x in eps_all if A.ep_hit(s.get("eps"), x)]
                need = {}
                for ep, shot in rows:
                    if ep not in seg:
                        continue
                    for who in shot.get("refs") or []:
                        who = str(who).strip()
                        if who in people:
                            need[who] = need.get(who, 0) + 1
                cast = st.get("cast") or {}
                for who, n in sorted(need.items(), key=lambda x: -x[1]):
                    if (cast.get(who) or {}).get(s.get("id")):
                        continue
                    e = people.get(who) or {}
                    # 只有「比整段更窄」的 eps 才真的能盖住某一集，和 pick_look 一个口径；
                    # 宽区间（如沈照夜暗卫 E01-E26 横跨全剧）不算兜住，否则会漏报
                    seg_n = A._span(s.get("eps"))
                    covered = any(l.get("eps") and A._span(l["eps"]) < seg_n
                                  and any(A.ep_hit(l["eps"], x) for x in seg)
                                  for l in (e.get("looks") or []))
                    if s.get("mixed") and not covered:
                        continue      # 预告/混剪段本来就该逐镜指定，不算缺口
                    warn.append({"stage": s.get("id"), "stage_name": s.get("name"), "who": who,
                                 "shots": n, "covered_by_eps": covered,
                                 "why": "这段没指定造型" + ("（有 eps 例外兜着）" if covered
                                                            else "，会退回默认图")})
            return self.send_json({"stages": st, "looks": looks, "warn": warn,
                                   "people": list(people)})
        if u.path == "/api/preflight":
            # 生成前校验（只读）：单集或单镜，前端点「出图」前先问一遍
            import refcheck as R
            if not p:
                return self.send_json({"error": "缺少 p"}, 400)
            ep = norm_ep(q.get("ep", [""])[0]) if q.get("ep", [""])[0] else ""
            shot = q.get("shot", [""])[0] or None
            return self.send_json(R.preflight(p, ep or None, only=[shot] if shot else None))
        if u.path == "/api/comfy":
            if not p:
                return self.send_json({"error": "缺少 p"}, 400)
            return self.send_json(comfy_board(p))
        if u.path == "/api/novel":
            if not p:
                return self.send_json({"error": "缺少 p"}, 400)
            import novel_import as NI
            file = q.get("file", [""])[0]
            lists = NI.list_novels(p)
            if not file:
                file = lists[0]["file"] if lists else ""
            text, fmt, stats = "", "", {}
            if file:
                try:
                    text = NI.read_novel(p, file)
                except Exception as e:
                    return self.send_json({"error": str(e)}, 404)
                fmt = file.rsplit(".", 1)[-1].lower()
                clean = NI.preclean(text)
                try:
                    sec = float(q.get("sec", ["120"])[0] or 120)
                except Exception:
                    sec = 120.0
                stats = {"chars": len(NI.cp(text)),
                         "chapters": len(NI.split_chapters(clean, "md" if fmt == "md" else "txt")),
                         "characters": NI.find_characters(clean)[:12],
                         "places": NI.find_places(clean)[:12],
                         "props": NI.find_props(clean)[:12],
                         "plan": NI.estimate_episodes(clean, "md" if fmt == "md" else "txt", sec)}
            return self.send_json({"ok": True, "novels": lists, "file": file,
                                   "fmt": fmt, "text": text, "stats": stats})
        if u.path == "/api/scripts":
            d = os.path.join(pdir(p), "剧本")
            eps = []
            gvs = os.path.join(pdir(p), "项目设定", "视觉设定.md")
            if os.path.isdir(d):
                for f in sorted(os.listdir(d)):
                    ed = os.path.join(d, f)
                    if os.path.isdir(ed) and f.upper().startswith("EP"):
                        docs = [x[:-3] for x in sorted(os.listdir(ed)) if x.lower().endswith(".md")]
                        if os.path.exists(gvs) and "视觉设定" not in docs:
                            docs.append("视觉设定")
                        try:
                            label = "E%02d" % int(f[2:])
                        except Exception:
                            label = f
                        eps.append({"ep": label, "dir": f, "docs": docs})
            return self.send_json({"eps": eps,
                                   "collection": any(os.path.exists(x) for x in (
                                       os.path.join(d, "剧本合集.md"),
                                       os.path.join(pdir(p), "状态", "全剧剧本_30集.md"))),
                                   "visual_setting": os.path.exists(gvs)})
        if u.path == "/api/script_work":
            ep = q.get("ep", ["E01"])[0]
            docs = SE.list_docs(p, ep)
            doc = q.get("doc", [""])[0] or (docs[0]["doc"] if docs else "剧本")
            try:
                text, fp = SE.read_text(p, ep, doc)
            except Exception as e:
                return self.send_json({"error": str(e)}, 404)
            corpus = script_corpus(p, ep, text)
            qc = SE.lint_script(p, ep, doc, text=text, corpus=corpus,
                                all_eps=list(corpus.keys()), save_report=True)
            return self.send_json({"ep": ep, "doc": doc, "docs": docs, "text": text,
                                   "path": os.path.relpath(fp, pdir(p)).replace("\\", "/"),
                                   "qc": qc, "history": SE.history(p, ep, doc)})
        if u.path == "/api/script_overview":
            try:
                return self.send_json(SE.overview(p))
            except Exception as e:
                return self.send_json({"error": "全剧质检失败：" + str(e)}, 500)
        if u.path == "/api/script_history":
            ep = q.get("ep", ["E01"])[0]
            doc = q.get("doc", [""])[0] or None
            return self.send_json({"ep": ep, "doc": doc or "", "history": SE.history(p, ep, doc)})
        if u.path == "/api/script":
            ep = norm_ep(q.get("ep", ["E01"])[0])
            doc = q.get("doc", ["剧本"])[0]
            try:
                ed = os.path.join(pdir(p), "剧本", "EP%03d" % int(ep[1:]))
            except Exception:
                ed = os.path.join(pdir(p), "剧本")
            collection = [os.path.join(pdir(p), "剧本", "剧本合集.md"),
                          os.path.join(pdir(p), "状态", "全剧剧本_30集.md")]
            if doc == "合集":
                fp = next((x for x in collection if os.path.exists(x)), collection[0])
            elif doc == "视觉设定":
                fp = os.path.join(pdir(p), "项目设定", "视觉设定.md")
            else:
                fp = os.path.join(ed, doc + ".md")
            if not os.path.exists(fp):
                if doc == "视觉设定":
                    return self.send_json({"error": "项目设定/视觉设定.md 不存在"}, 404)
                fp = next((x for x in collection if os.path.exists(x)), "")
            if not fp or not os.path.exists(fp):
                return self.send_json({"error": "没有剧本"}, 404)
            txt = open(fp, encoding="utf-8").read()
            if q.get("ep_only", [""])[0] == "1":
                try:
                    tag = "EP%03d" % int(ep[1:])
                except Exception:
                    tag = ep
                keep = []
                for blk in re.split(r"\n(?=(?:##|#)\s)", txt):
                    head = blk.split("\n", 1)[0].strip()
                    m2 = re.match(r"^##\s*(EP\d{3})-SC", head)          # 分场
                    m1 = re.match(r"^#\s*(EP\d{3})\s+", head)           # 集标题
                    if m2 and m2.group(1) == tag:
                        keep.append(blk.strip())
                    elif m1 and m1.group(1) == tag and "合集" not in head:
                        keep.append(head)
                txt = "\n\n".join(keep)
            return self.send_json({"ep": ep, "doc": doc, "text": txt,
                                   "lines": len([x for x in txt.split("\n") if x.strip()])})
        if u.path == "/api/shot":
            ep = q.get("ep", [""])[0]
            m = re.match(r"^EP0*(\d+)$", ep, re.I)     # 镜头名带 EP001 前缀，首帧表按 E01 命名
            if m:
                ep = "E%02d" % int(m.group(1))
            shot = q.get("shot", [""])[0]
            fp = os.path.join(pdir(p), "镜头", f"首帧表_{ep}.json")
            if not os.path.exists(fp):
                return self.send_json({"error": "没有这一集的首帧表"}, 404)
            d = json.load(open(fp, encoding="utf-8"))
            for s in d.get("shots", []):
                if s.get("name") == shot:
                    md = shot_media(p, ep, shot)
                    try:
                        import worker as W
                        md["prompts"] = W.prompt_pair(p, ep, shot)
                    except Exception as e:
                        md["prompts"] = {"error": str(e)[:200]}
                    lk = {}
                    try:
                        import assets as A
                        idx = A.load_index(p)
                        for nm in (s.get("refs") or []):
                            ent = (idx.get("人物") or {}).get(nm) or {}
                            if ent.get("looks"):
                                lk[nm] = [{"id": l.get("id"), "eps": l.get("eps") or []}
                                          for l in ent["looks"]]
                    except Exception:
                        pass
                    return self.send_json({"ok": True, "shot": s, "media": md, "looks": lk})
            return self.send_json({"error": "没有这个镜头"}, 404)
        if u.path == "/api/frames":
            ep = q.get("ep", [""])[0]
            shot = q.get("shot", [""])[0]
            alt = ""
            m = re.match(r"^EP0*(\d+)$", ep, re.I)
            if m:
                alt = "E%02d" % int(m.group(1))
            items = [x for x in frame_scope(p)
                     if (not ep or x.get("ep") in (ep, alt)) and (not shot or x.get("shot") == shot)]
            return self.send_json({"ok": True, "items": items[-12:][::-1]})
        if u.path == "/api/pacing":
            ep = q.get("ep", ["E01"])[0]
            preset = q.get("preset", [""])[0] or pacing_cfg().get("默认", "快")
            return self.send_json(pacing_stats(p, ep, preset))
        if u.path == "/api/prompt":
            kind = q.get("kind", [""])[0]
            name = q.get("name", [""])[0]
            nm = os.path.splitext(os.path.basename(name))[0]
            return self.send_json(prompt_payload(p, kind, nm))

        if u.path == "/api/asset":
            kind = q.get("kind", [""])[0]
            name = q.get("name", [""])[0]
            nm = os.path.splitext(os.path.basename(name))[0]
            vfp = os.path.join(pdir(p), "资产", "versions.json")
            ver = json.load(open(vfp, encoding="utf-8")) if os.path.exists(vfp) else {}
            grp = ver.get(kind) or {}
            cur = grp.get(nm) or {}
            if not cur:
                for kk in grp:
                    if kk == nm or kk.startswith(nm) or nm in kk:
                        cur = grp[kk]
                        break
            fp = asset_file(p, kind, nm)
            hist = []
            for h in cur.get("versions", []):
                h2 = dict(h)
                h2["url"] = media_url(p, h["file"])
                hist.append(h2)
            return self.send_json({
                "kind": kind, "name": nm,
                "url": media_url(p, os.path.join("资产", "人物" if kind == "造型" else kind,
                                                 os.path.basename(fp))) if os.path.exists(fp) else "",
                "version": cur.get("current", ""), "sha1": (hist[-1]["sha1"] if hist else ""),
                "history": hist, "refs": asset_refs(p, kind, nm),
                "used": len(asset_refs(p, kind, nm))})

        if u.path == "/media":
            f = q.get("f", [""])[0]
            target = os.path.normpath(os.path.join(pdir(p), f))
            if not target.startswith(os.path.normpath(pdir(p))) or not os.path.exists(target):
                return self.send_json({"error": "not found"}, 404)
            self.serve_file(target)
            return
        return self.send_json({"error": "bad route"}, 404)

    def serve_file(self, fp):
        size = os.path.getsize(fp)
        ctype = "video/mp4" if fp.endswith(".mp4") else ("image/png" if fp.endswith(".png") else
                "audio/wav" if fp.endswith(".wav") else "application/octet-stream")
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            start = int(m.group(1) or 0)
            end = int(m.group(2)) if m.group(2) else size - 1
            end = min(end, size - 1)
            self.send_response(206)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Length", str(end - start + 1))
            self.end_headers()
            with open(fp, "rb") as f:
                f.seek(start)
                self.wfile.write(f.read(end - start + 1))
        else:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with open(fp, "rb") as f:
                self.wfile.write(f.read())

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode() or "{}")
        if u.path == "/api/novel_save":
            import novel_import as NI
            p = body.get("p")
            if not p:
                return self.send_json({"ok": False, "error": "缺少 p"}, 400)
            text = body.get("text") or ""
            if len(text) > 8 * 1024 * 1024:
                return self.send_json({"ok": False, "error": "原文超过 8MB，拒绝写入"}, 400)
            try:
                info = NI.save_novel(p, text, body.get("fmt") or "txt", body.get("name") or "")
            except ValueError as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
            clean = NI.preclean(text)
            return self.send_json({"ok": True, "novel": info, "novels": NI.list_novels(p),
                                   "stats": {"chars": len(NI.cp(text)),
                                             "chapters": len(NI.split_chapters(clean, info["fmt"])),
                                             "characters": NI.find_characters(clean)[:12],
                                             "places": NI.find_places(clean)[:12],
                                             "props": NI.find_props(clean)[:12]}})
        if u.path == "/api/novel_plan":
            import novel_import as NI
            text = body.get("text") or ""
            if not text.strip():
                try:
                    text = NI.read_novel(body.get("p") or "", body.get("file") or "")
                except Exception:
                    text = ""
            if not text.strip():
                return self.send_json({"ok": False, "error": "没有原文可算"}, 400)
            try:
                sec = float(body.get("sec_per_ep") or 120)
            except Exception:
                sec = 120.0
            try:
                plan = NI.estimate_episodes(text, body.get("fmt") or "txt", sec)
            except Exception as e:
                return self.send_json({"ok": False, "error": str(e)}, 500)
            return self.send_json({"ok": True, "plan": plan})
        if u.path == "/api/novel_to_script":
            import novel_import as NI
            p = body.get("p")
            if not p:
                return self.send_json({"ok": False, "error": "缺少 p"}, 400)
            text = body.get("text") or ""
            if not text.strip():
                try:
                    text = NI.read_novel(p, body.get("file") or "")
                except Exception as e:
                    return self.send_json({"ok": False, "error": str(e)}, 400)
            try:
                r = NI.import_novel(p, text, fmt=body.get("fmt") or "txt",
                                    episodes=int(body.get("episodes") or NI.DEFAULT_EPS),
                                    ep_chars=int(body.get("ep_chars") or 0),
                                    mode=body.get("mode") or "auto",
                                    book_title=body.get("title") or "",
                                    overwrite=bool(body.get("overwrite")),
                                    write=bool(body.get("write", True)),
                                    sec_per_ep=float(body.get("sec_per_ep") or 0))
            except ValueError as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
            except Exception as e:
                return self.send_json({"ok": False, "error": "导入失败：" + str(e)}, 500)
            for x in r["reports"]:
                x.pop("md", None)
            return self.send_json(r)
        if u.path == "/api/assets_extract":
            import novel_import as NI
            p = body.get("p")
            if not p:
                return self.send_json({"ok": False, "error": "缺少 p"}, 400)
            text = body.get("text") or ""
            if not text.strip():
                src = body.get("source") or "novel"
                try:
                    if src == "scripts":
                        text = "\n".join(
                            open(os.path.join(pdir(p), "剧本", d, "剧本.md"), encoding="utf-8").read()
                            for d in sorted(os.listdir(os.path.join(pdir(p), "剧本")))
                            if d.startswith("EP") and os.path.exists(
                                os.path.join(pdir(p), "剧本", d, "剧本.md")))
                    else:
                        text = NI.read_novel(p, body.get("file") or "")
                except Exception as e:
                    return self.send_json({"ok": False, "error": str(e)}, 400)
            kinds = body.get("kinds") or ["人物", "地点", "道具"]
            try:
                r = NI.extract_assets(p, NI.preclean(text), write=bool(body.get("write", True)),
                                      kinds=tuple(k for k in kinds if k in ("人物", "地点", "道具")))
            except Exception as e:
                return self.send_json({"ok": False, "error": "提取失败：" + str(e)}, 500)
            return self.send_json({"ok": True, **r})
        if u.path == "/api/project_new":
            import new_project as NP
            pid = (body.get("id") or "").strip() or NP.next_id()
            try:
                meta = NP.create_project(pid, body.get("title"), alias=body.get("alias"),
                                         genre=body.get("genre") or "待定",
                                         episodes=body.get("episodes") or 0,
                                         mode=body.get("mode") or "period",
                                         anchor_zh=body.get("anchor_zh") or "",
                                         anchor_en=body.get("anchor_en") or "",
                                         fps=body.get("fps") or 24,
                                         aspect=body.get("aspect") or "9:16")
            except ValueError as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
            except Exception as e:
                return self.send_json({"ok": False, "error": "创建失败：" + str(e)}, 500)
            return self.send_json({"ok": True, "project": meta, "projects": list_projects()})
        if u.path == "/api/script_save":
            p, ep = body.get("p"), body.get("ep")
            doc = body.get("doc") or "剧本"
            text = body.get("text") or ""
            if not (p and ep):
                return self.send_json({"error": "缺少 p / ep"}, 400)
            if len(text) > 2 * 1024 * 1024:
                return self.send_json({"error": "剧本超过 2MB，拒绝写入"}, 400)
            try:
                info = SE.save_text(p, ep, doc, text, body.get("note") or "")
            except Exception as e:
                return self.send_json({"error": "保存失败：" + str(e)}, 400)
            corpus = script_corpus(p, ep, text)
            qc = SE.lint_script(p, ep, doc, text=text, corpus=corpus,
                                all_eps=list(corpus.keys()), save_report=True)
            return self.send_json({"ok": True, "save": info, "qc": qc,
                                   "history": SE.history(p, ep, doc)})
        if u.path == "/api/script_qc":
            p, ep = body.get("p"), body.get("ep")
            doc = body.get("doc") or "剧本"
            text = body.get("text")
            if not (p and ep):
                return self.send_json({"error": "缺少 p / ep"}, 400)
            if text is None:
                try:
                    text, _ = SE.read_text(p, ep, doc)
                except Exception as e:
                    return self.send_json({"error": str(e)}, 404)
            corpus = script_corpus(p, ep, text)
            qc = SE.lint_script(p, ep, doc, text=text, corpus=corpus,
                                all_eps=list(corpus.keys()), save_report=False)
            return self.send_json({"ok": True, "qc": qc})
        if u.path == "/api/script_polish":
            p, ep = body.get("p"), body.get("ep")
            text = body.get("text")
            if not (p and ep):
                return self.send_json({"error": "缺少 p / ep"}, 400)
            if text is None:
                try:
                    text, _ = SE.read_text(p, ep, body.get("doc") or "剧本")
                except Exception as e:
                    return self.send_json({"error": str(e)}, 404)
            modes = body.get("modes") or None
            try:
                r = SE.polish_suggestions(text, ep, modes)
            except Exception as e:
                return self.send_json({"error": "润色建议生成失败：" + str(e)}, 500)
            return self.send_json({"ok": True, **r})
        if u.path == "/api/script_apply":
            p, ep = body.get("p"), body.get("ep")
            text = body.get("text") or ""
            edits = body.get("edits") or []
            if not (p and ep):
                return self.send_json({"error": "缺少 p / ep"}, 400)
            if len(edits) > 200:
                return self.send_json({"error": "一次最多应用 200 条建议"}, 400)
            try:
                new_text, applied, failed = SE.apply_edits(text, edits)
            except Exception as e:
                return self.send_json({"error": "应用失败：" + str(e)}, 400)
            return self.send_json({"ok": True, "text": new_text, "applied": applied, "failed": failed})
        if u.path == "/api/script_restore":
            p, ep = body.get("p"), body.get("ep")
            doc, file = body.get("doc") or "剧本", body.get("file") or ""
            if not (p and ep and file):
                return self.send_json({"error": "缺少 p / ep / file"}, 400)
            try:
                text = SE.restore(p, ep, doc, file)
            except Exception as e:
                return self.send_json({"error": "恢复失败：" + str(e)}, 400)
            corpus = script_corpus(p, ep, text)
            qc = SE.lint_script(p, ep, doc, text=text, corpus=corpus,
                                all_eps=list(corpus.keys()), save_report=True)
            return self.send_json({"ok": True, "text": text, "qc": qc,
                                   "history": SE.history(p, ep, doc)})
        if u.path == "/api/review":
            p, ep, shot = body.get("p"), body.get("ep"), body.get("shot")
            state = body.get("state")            # accepted | rejected | clear
            if not (p and ep and shot):
                return self.send_json({"error": "缺少参数"}, 400)
            rv = review_load(p)
            if state == "clear":
                rv.pop(shot, None)
            else:
                if state not in ("accepted", "rejected"):
                    return self.send_json({"error": "state 只能是 accepted / rejected / clear"}, 400)
                rv[shot] = {"state": state, "note": body.get("note", ""),
                            "at": time.strftime("%Y-%m-%d %H:%M:%S")}
            review_save(p, rv)
            return self.send_json({"ok": True, "gate": gate(p, ep)})
        if u.path == "/api/shot":
            p, ep, shot = body.get("p"), body.get("ep"), body.get("shot")
            patch = body.get("patch") or {}
            if not (p and ep and shot):
                return self.send_json({"error": "缺少 p / ep / shot"}, 400)
            m = re.match(r"^EP0*(\d+)$", str(ep), re.I)   # 页面用 EP001，首帧表按 E01 命名
            if m:
                ep = "E%02d" % int(m.group(1))
            fp = os.path.join(pdir(p), "镜头", f"首帧表_{ep}.json")
            if not os.path.exists(fp):
                return self.send_json({"error": "没有这一集的首帧表"}, 404)
            d = json.load(open(fp, encoding="utf-8"))
            idx = next((i for i, x in enumerate(d.get("shots", [])) if x.get("name") == shot), None)
            if idx is None:
                return self.send_json({"error": "没有这个镜头"}, 404)
            s0 = d["shots"][idx]
            allowed = {"refs", "frame", "motion", "motion_en", "line", "len", "vo", "sound", "music",
                       "looks", "plan", "frame_prompt_override", "h3_prompt_override", "cast"}
            ref_warn = []
            bad = [k for k in patch if k not in allowed]
            if bad:
                return self.send_json({"error": "不支持改这些字段：" + ", ".join(bad)}, 400)
            if "plan" in patch:
                pv = str(patch["plan"]).strip()
                ids = set()
                reg_p = os.path.join(HERE, "方案注册表.json")
                if os.path.exists(reg_p):
                    ids = set(json.load(open(reg_p, encoding="utf-8")).get("schemes", {}))
                if pv and (not re.match(r"^P\d{2}/F\d{2}$", pv)
                           or pv.split("/")[0] not in ids or pv.split("/")[1] not in ids):
                    return self.send_json({"error": "plan 必须是 Pxx/Fxx，且两个编号都在 方案注册表.json 里，例如 P02/F02"}, 400)
                patch["plan"] = pv
            for k, v in patch.items():
                if k == "len":
                    try:
                        v = int(v)
                    except Exception:
                        return self.send_json({"error": "len 必须是整数"}, 400)
                    if v < 5 or v > 192 or v % 17 != 5:
                        return self.send_json({"error": "len 必须落在 17k+5 且 5–192，例如 124/141/158/175/192"}, 400)
                if k == "refs":
                    # 保存不拦（编辑分镜时先写名字后建资产是常态），只回报哪些解析不到；
                    # 真正的拦截在生成前 preflight。群演卡命中的名字不算错。
                    v = [str(x).strip() for x in (v or []) if str(x).strip()]
                    import refcheck as R
                    ref_warn = [x for x in v if R.resolve_ref(p, x, ep, s0)[0] in (None, "look_missing")]
                if k == "vo":
                    v = bool(v)
                if k == "looks":
                    v = {str(a).strip(): str(b).strip() for a, b in (v or {}).items()
                         if str(a).strip() and str(b).strip()}
                    if not v:                      # 全部选"自动"= 删掉覆盖，按剧集区间走
                        s0.pop("looks", None)
                        continue
                if k.endswith("_prompt_override"):
                    v = ("" if v is None else str(v)).strip()
                    if not v:                     # 清空 = 恢复自动生成
                        s0.pop(k, None)
                        continue
                s0[k] = v
            bak = os.path.join(pdir(p), "镜头", f"首帧表_{ep}_bak_{time.strftime('%Y%m%d_%H%M%S')}.json")
            if not os.path.exists(bak):
                shutil.copyfile(fp, bak)
            json.dump(d, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            return self.send_json({"ok": True, "shot": s0, "backup": os.path.basename(bak),
                                   "refs_warn": ref_warn})
        if u.path == "/api/frame":
            p, ep, shot = body.get("p"), body.get("ep"), body.get("shot")
            if not (p and ep and shot):
                return self.send_json({"error": "缺少 p / ep / shot"}, 400)
            # lint 前移：refs 解析不到就不许排图，否则出了也是错的
            import refcheck as R
            m = re.match(r"^EP0*(\d+)$", str(ep), re.I)
            epn = "E%02d" % int(m.group(1)) if m else str(ep)
            pf = R.preflight(p, epn, only=[shot])
            if not pf["ok"] and not body.get("force"):
                return self.send_json({"ok": False, "preflight": pf,
                                       "error": "这一镜有 %d 处资产解析不了，先修再出图"
                                                % len(pf["blocks"])}, 409)
            rec, err = frame_submit(p, ep, shot, body.get("prompt"), body.get("seed") or 0,
                                    bool(body.get("auto")))
            if err:
                return self.send_json({"error": err}, 400)
            return self.send_json({"ok": True, "task": rec})
        if u.path == "/api/frame_adopt":
            p, ep, shot = body.get("p"), body.get("ep"), body.get("shot")
            rel = body.get("file") or ""
            if not (p and ep and shot and rel):
                return self.send_json({"error": "缺少 p / ep / shot / file"}, 400)
            url, err = frame_adopt(p, ep, shot, rel)
            if err:
                return self.send_json({"error": err}, 400)
            return self.send_json({"ok": True, "url": url})
        if u.path == "/api/lock":
            p = body.get("p")
            L = body.get("lock")
            if not p:
                return self.send_json({"error": "缺少项目"}, 400)
            if not isinstance(L, dict):
                return self.send_json({"error": "lock 必须是对象"}, 400)
            if not str(L.get("era") or "").strip():
                return self.send_json({"error": "“时代”不能为空"}, 400)
            for k in ("must_zh", "ban_zh"):
                v = L.get(k)
                if v is None:
                    L[k] = []
                if not isinstance(L[k], list):
                    return self.send_json({"error": "%s 必须是数组" % k}, 400)
                L[k] = [str(x).strip() for x in L[k] if str(x).strip()]
            w = L.get("wardrobe_zh")
            if w is not None and not isinstance(w, dict):
                return self.send_json({"error": "wardrobe_zh 必须是 角色→服装 的对象"}, 400)
            fp = lock_path(p)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            bak = ""
            if os.path.exists(fp):
                hd = os.path.join(pdir(p), "项目设定", "历史")
                os.makedirs(hd, exist_ok=True)
                bak = os.path.join(hd, "世界锁定_%s.json" % time.strftime("%Y%m%d_%H%M%S"))
                shutil.copyfile(fp, bak)
            open(fp, "w", encoding="utf-8").write(json.dumps(L, ensure_ascii=False, indent=2) + "\n")
            return self.send_json({"ok": True,
                                   "backup": os.path.relpath(bak, pdir(p)) if bak else "",
                                   "prefix": lock_prefix(p),
                                   "lock": lock_of(p)})
        if u.path == "/api/stages":
            import assets as A
            p = body.get("p")
            if not p:
                return self.send_json({"ok": False, "error": "缺少 p"}, 400)
            st = A.load_stages(p)
            if isinstance(body.get("cast"), dict):
                clean = {}
                for who, m in body["cast"].items():
                    who = str(who or "").strip()
                    if not who or not isinstance(m, dict):
                        continue
                    mm = {str(k): str(v).strip() for k, v in m.items() if str(v or "").strip()}
                    if mm:
                        clean[who] = mm
                st["cast"] = clean
            if isinstance(body.get("stages"), list) and body["stages"]:
                st["stages"] = body["stages"]
            A.save_stages(p, st)
            return self.send_json({"ok": True, "stages": st})
        if u.path == "/api/groupcast":
            import refcheck as R
            p = body.get("p")
            if not p:
                return self.send_json({"ok": False, "error": "缺少 p"}, 400)
            if body.get("del"):
                R.gc_delete(p, body.get("name"))
                return self.send_json({"ok": True, "deleted": body.get("name")})
            try:
                c = R.gc_upsert(p, body.get("name"), look=body.get("look"), face=body.get("face"),
                                note=body.get("note"), count=body.get("count"),
                                eps=body.get("eps"), aliases=body.get("aliases"))
            except Exception as e:
                return self.send_json({"ok": False, "error": str(e)}, 400)
            return self.send_json({"ok": True, "card": dict(c, name=body.get("name"))})
        if u.path == "/api/assets":
            import asset_gen as AG
            p = body.get("p")
            if not p:
                return self.send_json({"error": "缺少 p"}, 400)
            kinds = body.get("kinds") or None
            if kinds in ("all", "ALL", "全部"):
                kinds = None
            if isinstance(kinds, str):
                kinds = [x for x in kinds.split(",") if x]
            dry = body.get("dry", False)
            items = AG.todo(p, kinds, bool(body.get("force")))
            if dry:
                return self.send_json({"ok": True, "total": len(items),
                                       "items": [{"kind": k, "name": n} for k, n in items[:50]]})
            if not items:
                return self.send_json({"ok": True, "total": 0, "job": None,
                                       "message": "所有资产都已有图，要重出请勾“重出全部”"})
            shot = ",".join(kinds) if kinds else "ALL"
            with JLOCK:
                dup = [j for j in JOBS if j["p"] == p and j["op"] == "assets_all"
                       and j["state"] in ("queued", "running")]
                if dup:
                    return self.send_json({"ok": True, "dup": True, "job": job_public(dup[0]), "total": len(items)})
                job = new_job(p, "assets_all", "ASSETS", shot, bool(body.get("force")))
                save_jobs()
            return self.send_json({"ok": True, "job": job_public(job), "total": len(items)})
        if u.path == "/api/prompt":
            import asset_gen as AG
            p, kind, name = body.get("p"), body.get("kind"), body.get("name")
            if not (p and kind and name):
                return self.send_json({"error": "缺少 p / kind / name"}, 400)
            nm = os.path.splitext(os.path.basename(str(name)))[0]
            text = body.get("text")
            AG.prompt_set(p, kind, nm, "" if text is None else str(text))
            return self.send_json(prompt_payload(p, kind, nm))
        if u.path == "/api/asset_gen":
            p, kind, name = body.get("p"), body.get("kind"), body.get("name")
            if not (p and kind and name):
                return self.send_json({"error": "缺少 p / kind / name"}, 400)
            nm = os.path.splitext(os.path.basename(str(name)))[0]
            if "text" in body:
                import asset_gen as AG
                AG.prompt_set(p, kind, nm, "" if body.get("text") is None else str(body.get("text")))
            with JLOCK:
                dup = [j for j in JOBS if j["p"] == p and j["op"] == "asset_gen"
                       and j["shot"] == kind + "|" + nm and j["state"] in ("queued", "running")]
                if dup:
                    return self.send_json({"ok": True, "dup": True, "job": job_public(dup[0])})
                job = new_job(p, "asset_gen", "ASSETS", kind + "|" + nm, True)
                save_jobs()
            return self.send_json({"ok": True, "job": job_public(job)})
        if u.path == "/api/asset_look":
            import assets as A
            p, kind, name, look = body.get("p"), body.get("kind"), body.get("name"), body.get("look")
            if not (p and kind and name and look):
                return self.send_json({"error": "缺少 p / kind / name / look"}, 400)
            A.add_look(p, kind, name, look, body.get("file"), body.get("eps", ""), body.get("desc", ""))
            return self.send_json({"ok": True})
        if u.path == "/api/media_del":
            p, ep, shot, kind = body.get("p"), body.get("ep"), body.get("shot"), body.get("kind")
            if not (p and ep and shot and kind):
                return self.send_json({"error": "缺少 p / ep / shot / kind"}, 400)
            ok, msg = media_delete(p, ep, shot, kind)
            if not ok:
                return self.send_json({"error": msg}, 400)
            return self.send_json({"ok": True, "moved_to": msg})
        if u.path == "/api/shot_frame":
            import base64
            p, ep, shot = body.get("p"), body.get("ep"), body.get("shot")
            raw = body.get("png_base64") or ""
            if not (p and ep and shot and raw):
                return self.send_json({"error": "缺少 p / ep / shot / png_base64"}, 400)
            if raw.startswith("data:"):
                raw = raw.split(",", 1)[-1]
            try:
                blob = base64.b64decode(raw)
            except Exception:
                return self.send_json({"error": "图片数据无法解码"}, 400)
            if len(blob) < 1000 or len(blob) > 12 * 1024 * 1024:
                return self.send_json({"error": "图片大小异常（需 1KB–12MB）"}, 400)
            fr = os.path.join(pdir(p), "镜头", "首帧")
            os.makedirs(fr, exist_ok=True)
            dst = os.path.join(fr, f"首帧_{shot}.png")
            if os.path.exists(dst):
                hd = os.path.join(fr, "历史")
                os.makedirs(hd, exist_ok=True)
                shutil.copyfile(dst, os.path.join(hd, f"{shot}_{time.strftime('%Y%m%d_%H%M%S')}.png"))
            open(dst, "wb").write(blob)
            return self.send_json({"ok": True, "url": media_url(p, os.path.join("镜头", "首帧", f"首帧_{shot}.png")),
                                   "bytes": len(blob)})
        if u.path == "/api/job":
            jid, do = body.get("id"), body.get("do")   # cancel | retry
            with JLOCK:
                j = find_job(jid)
                if not j:
                    return self.send_json({"ok": False, "error": "没有这个作业"}, 404)
                if do == "cancel":
                    ok = job_cancel(j)
                    save_jobs()
                    return self.send_json({"ok": ok, "job": job_public(j),
                                           "error": None if ok else "该作业已结束，无法取消"})
                if do == "retry":
                    if j["state"] in ("queued", "running"):
                        return self.send_json({"ok": False, "error": "该作业还在队列里，先取消再重试"}, 409)
                    nj = new_job(j["p"], j["op"], j["ep"], j["shot"], j["force"])
                    save_jobs()
                    return self.send_json({"ok": True, "job": job_public(nj),
                                           "pos": len(queued_jobs(j["p"]))})
                return self.send_json({"ok": False, "error": "do 只能是 cancel / retry"}, 400)
        if u.path != "/api/action":
            return self.send_json({"error": "bad route"}, 404)
        p = body.get("p")
        op = body.get("op")   # preview|final|vo|qc|dub|stop
        ep = body.get("ep")
        shot = body.get("shot")
        force = body.get("force", False)
        dry = body.get("dry", False)
        if op == "review_auto" and p and ep:
            shots = shots_meta(p, ep)
            qcf = os.path.join(pdir(p), "产出", "质检", f"{ep}.json")
            qc = json.load(open(qcf, encoding="utf-8")) if os.path.exists(qcf) else {"shots": []}
            by = {x.get("shot"): x for x in qc.get("shots", [])}
            rv = review_load(p)
            marked, skipped = [], []
            for x in shots:
                q = by.get(x["name"])
                if not q:
                    skipped.append({"shot": x["name"], "why": "没有质检数据，先跑 qc"})
                    continue
                jit = float(q.get("jit_mean") or 0)
                if q.get("asr_ok") is False:
                    skipped.append({"shot": x["name"], "why": "音轨 ASR 未达标 %.3f" % float(q.get("asr_ratio") or 0)})
                    continue
                if not (6.0 <= jit <= 40.0):
                    skipped.append({"shot": x["name"], "why": "帧间差 %.1f 超出 6–40" % jit})
                    continue
                note = ["音轨ASR %.3f" % q["asr_ratio"] if q.get("asr_ok") else "无台词镜",
                        "帧间差 %.1f" % jit]
                if q.get("baked"):
                    note.append("画面自带字幕「%s」，交付走 srt 不烧录" % "/".join(q["baked"][:2]))
                rv[x["name"]] = {"state": "accepted", "note": " | ".join(note),
                                 "at": time.strftime("%Y-%m-%d %H:%M:%S"), "auto": True}
                marked.append(x["name"])
            review_save(p, rv)
            return self.send_json({"ok": True, "marked": marked, "skipped": skipped, "gate": gate(p, ep)})
        if op == "final" and ep and not shot:
            g = gate(p, ep)
            if not g["ok"] and not force:
                return self.send_json({"ok": False, "gate": g,
                                       "error": f"审片未达标：通过 {g['accepted']}/{g['shots']}，需 {g['need']} 镜"
                                                + (f"；还有 {len(g['rejected'])} 镜被退回" if g["rejected"] else "")}, 403)
            if dry:
                return self.send_json({"ok": True, "dry": True, "gate": g})
        # ---- 全剧级操作：一次把 18 集全排上，worker 内部逐集跑、异常不中断 ----
        if op in ("frames_all", "direct_all_preview", "direct_all_final"):
            if not p:
                return self.send_json({"error": "缺少项目"}, 400)
            ep = "ALL"
            shot = None
            if op != "frames_all" and not force and op == "direct_all_final":
                eps_ = [e for e in episode_ids(p)]
                bad = [(e, gate(p, e)) for e in eps_]
                need = [(e, g) for e, g in bad if not g["ok"]]
                if need and not dry:
                    return self.send_json({"ok": False, "gate": {e: g for e, g in need},
                                           "error": f"{len(need)} 集审片未达标，可勾选“强制”再跑："
                                                    + "、".join(f"{e}({g['accepted']}/{g['shots']})" for e, g in need[:6])}, 403)
                if dry:
                    return self.send_json({"ok": True, "dry": True, "need": [e for e, _ in need]})
        if dry:
            return self.send_json({"ok": True, "dry": True})
        # ---- 集级清空：把这一档已出的视频整批归档，不出片 ----
        if op in ("clear_preview", "clear_final"):
            if not (p and ep):
                return self.send_json({"error": "缺少 p / ep"}, 400)
            kind = "preview" if op == "clear_preview" else "final"
            tier_cn = "预览" if kind == "preview" else "正式"
            busy_ops = ({"preview", "episode", "render_all", "direct_preview", "direct_all_preview"}
                        if kind == "preview" else
                        {"final", "episode_final", "render_all", "direct_final", "direct_all_final"})
            with JLOCK:
                busy = [j for j in JOBS if j["p"] == p and j["state"] in ("queued", "running")
                        and j["op"] in busy_ops]
                if busy and not force:
                    return self.send_json({"ok": False,
                                           "error": "%s档还有 %d 个作业在跑，先点“停止”再清空"
                                                    % (tier_cn, len(busy))}, 409)
                n, dest, err = clear_tier(p, ep, kind)
            if err:
                return self.send_json({"ok": False, "error": err}, 400)
            return self.send_json({"ok": True, "count": n, "moved_to": dest})
        # ---- 拼合：分集 / 全剧。纯 ffmpeg，不走 GPU 队列，独立线程跑 ----
        if op in ("stitch_preview", "stitch_final"):
            if not p:
                return self.send_json({"error": "缺少项目"}, 400)
            tier_cn = "预览" if op == "stitch_preview" else "正式"
            scope = "ALL" if (ep in (None, "", "ALL")) else ep
            key = "%s|%s" % (p, tier_cn)
            with STITCH_LOCK:
                if STITCH_BUSY.get(key):
                    return self.send_json({"ok": False, "error": "%s拼合已经在跑，等它结束再点" % tier_cn}, 409)
                if scope == "ALL":
                    st = stitch_state(p)
                    miss = st["missing_preview"] if tier_cn == "预览" else st["missing_final"]
                    if miss and not force:
                        return self.send_json({"ok": False, "missing": miss,
                                               "error": "还有 %d 集没有%s成片，先把这些集拼出来：%s"
                                                        % (len(miss), tier_cn, "、".join(miss[:8]))}, 400)
                else:
                    src = os.path.join(pdir(p), "产出", "预览" if tier_cn == "预览" else "正式", scope)
                    if not os.path.isdir(src) or not glob.glob(os.path.join(src, "*.mp4")):
                        return self.send_json({"ok": False,
                                               "error": "%s 还没有%s逐镜视频，先出片再拼" % (scope, tier_cn)}, 400)
                STITCH_BUSY[key] = scope
            cmd = worker_cmd(p, op, scope, None, force)

            def _go(cmd=cmd, key=key):
                try:
                    subprocess.run(cmd, cwd=HERE,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                except Exception:
                    pass
                finally:
                    with STITCH_LOCK:
                        STITCH_BUSY.pop(key, None)

            threading.Thread(target=_go, daemon=True).start()
            return self.send_json({"ok": True, "async": True, "scope": scope, "tier": tier_cn})
        # ---- lint 前移：要跑首帧的作业，先把 refs 解析一遍再排队 ----
        FRAME_OPS = {"preview", "final", "episode", "episode_final", "frames_all", "render_all",
                     "direct_preview", "direct_final", "direct_all_preview", "direct_all_final"}
        if op in FRAME_OPS and p and not force:
            import refcheck as R
            m = re.match(r"^EP0*(\d+)$", str(ep or ""), re.I)
            epn = ("E%02d" % int(m.group(1))) if m else (None if str(ep or "").upper() in ("", "ALL") else ep)
            pf = R.preflight(p, epn, only=[shot] if shot else None)
            if not pf["ok"]:
                bad = pf["blocks"]
                return self.send_json({"ok": False, "preflight": pf,
                                       "error": "%d 处资产解析不了（%d 镜），先修再排：%s"
                                                % (len(bad), len({(b["ep"], b["shot"]) for b in bad}),
                                                   "；".join("%s/%s %s" % (b["ep"], b["shot"], b["name"])
                                                            for b in bad[:5]))
                                                + ("…可勾“强制”跳过" if len(bad) > 5 else "；也可勾“强制”跳过")}, 409)
        with JLOCK:
            if op == "stop":
                n = 0
                rj = running_job(p)
                if rj and job_cancel(rj):
                    n += 1
                for j in queued_jobs(p):
                    if job_cancel(j):
                        n += 1
                save_jobs()
                return self.send_json({"ok": True, "stopped": n})
            dup = [j for j in JOBS if j["p"] == p and j["op"] == op and j["ep"] == ep
                   and (j["shot"] or None) == (shot or None) and j["state"] in ("queued", "running")]
            if dup:
                return self.send_json({"ok": True, "dup": True, "job": job_public(dup[0])})
            job = new_job(p, op, ep, shot, force)
            save_jobs()
            rj = running_job()
        return self.send_json({"ok": True, "job": job_public(job), "pos": len(queued_jobs()),
                               "running": job_public(rj) if rj else None})


if __name__ == "__main__":
    jobs_load()
    threading.Thread(target=scheduler, daemon=True).start()
    print(f"豆包短剧工厂控制台 http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
