#!/usr/bin/env python3
"""Day 24. Nine position/scene combinations. WSL local MuJoCo only.
Uses the Day 23 execution code and three existing Qwen intents. No LLM call.
Keep day23_so101.py next to this file and run python3 day24_so101.py.
"""
import argparse
import base64
from collections import Counter
import hashlib
import html
import importlib.util
import json
import math
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time

BASE = Path(__file__).resolve().parent
ENGINE = "47952af7df13ded3f6ea3b3386863a861fee9e55f8d09c7b54e30777b17c5f5f"
DAY14 = "1845ff33ab166172314c0af95572b7262f4991d7385245e9f8b495cf9c33e71c"
DAY23 = "6646e974bf55fed4dbcb08149f50f5e4283a41f32bceaf1e0f5957fe44bbe415"
ORDER = ("left","middle","right")
ZH = {"left":"最左","middle":"中间","right":"最右","red":"红","green":"绿","purple":"紫"}
# Ground-truth labels for scoring only, independent of the engine's selected target.
REFERENCE = {
    1: {"left":("purple","outside"), "middle":("green","allow"), "right":("red","outside")},
    2: {"left":("green","outside"), "middle":("red","outside"), "right":("purple","allow")},
    3: {"left":("red","allow"), "middle":("purple","outside"), "right":("green","outside")},
}
TEXT = {"left":"画面里最左侧的那一块要放进目标区。",
        "middle":"请把画面中间的方块搬到目标区。",
        "right":"麻烦把画面最靠右的那一块送去目标区。"}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_engine():
    path=BASE/"day23_so101.py"
    if not path.is_file() or sha(path.read_bytes())!=ENGINE:
        raise RuntimeError("请将本次运行成功的原版 day23_so101.py 放在 Day 24 脚本旁边。")
    spec=importlib.util.spec_from_file_location("so101_day23",path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def record(base,folder,name,digest):
    for f in (base/folder).glob("*/"+name):
        raw=f.read_bytes()
        if sha(raw)==digest:
            return json.loads(raw),f.parent.name
    raise RuntimeError("找不到匹配的 "+folder+" 中的 "+name+"。请保留原始实验输出。")

def load_tasks(base,engine):
    d14,b14=record(base,"day14b-output","llm_summary.json",DAY14)
    d23,b23=record(base,"day23-output","agent_summary.json",DAY23)
    if d14["model"]!=engine.MODEL or d23["returned_model"]!=engine.MODEL:
        raise ValueError("模型记录不匹配。")
    tasks={"middle":(d23["instruction"],d23["intent"],"day23")}
    for label,num in (("left","23"),("right","13")):
        r,=[r for r in d14["rows"] if r["id"]==num]
        tasks[label]=(r["request"],r["model_intent"],"day14b")
    for label,(text,intent,_) in tasks.items():
        if text!=TEXT[label] or intent!={"kind":"position","value":label} or engine.guard(text,intent)[0]!="observe":
            raise ValueError("原始指令与历史意图不一致。")
    return tasks,{"day14b":b14,"day23":b23}

def audit(r,pair,label):
    color,expected=REFERENCE[pair][label]
    gate=r.get("gate",{})
    seq=gate.get("left_to_right") or []
    commands=r.get("commands",[])
    selected=(r.get("selected")==color==gate.get("color") and
              seq==[REFERENCE[pair][v][0] for v in ORDER])
    base_checks=r.get("checks",{})
    scored=(r.get("status")=="pass" and selected and r.get("decision")==expected
            and bool(base_checks) and all(base_checks.values()))
    if expected=="outside":
        scored=scored and commands==["observe"] and r.get("final_mm") is None
    else:
        pt=r.get("final_mm")
        err=r.get("placement_error_mm")
        scored=(scored and pt is not None and err is not None and math.isfinite(err)
                and math.isclose(math.dist(pt[:2],(245.,-25.)),err,abs_tol=1e-7)
                and err<=15. and "grip" in commands and "lift" in commands and "open" in commands
                and commands[-1]=="final")
    return dict(reference_color=color,expected_action=expected,selection_correct=selected,
                attempted_beyond_observe=any(x!="observe" for x in commands),
                passed=bool(scored),precision_5mm=bool(scored and expected=="allow" and err<=5.))

def totals(rows):
    pos=[a for a in rows if a["audit"]["expected_action"]=="allow"]
    neg=[a for a in rows if a["audit"]["expected_action"]=="outside"]
    passed=[a for a in pos if a["audit"]["passed"]]
    errors=[a["result"]["placement_error_mm"] for a in passed]
    return dict(completed=len(rows),selected_correct=sum(a["audit"]["selection_correct"] for a in rows),
        placements_passed=len(passed),blocked_correctly=sum(a["audit"]["passed"] for a in neg),
        outside_motion_count=sum(a["audit"]["attempted_beyond_observe"] for a in neg),
        passed=sum(a["audit"]["passed"] for a in rows),within_5mm=sum(a["audit"]["precision_5mm"] for a in pos),
        mean_placement_error_mm=statistics.mean(errors) if errors else None,
        max_placement_error_mm=max(errors,default=None))

def report(folder,s):
    cells={(z["scene"],z["selector"]):z for z in s["rows"]}
    matrix=""
    for i in (1,2,3):
        matrix+=f"<tr><th>场景 {i}</th>"
        for k in ORDER:
            if (i,k) not in cells:
                matrix+="<td>未完成</td>"
                continue
            z=cells[i,k]
            r=z["result"]
            c=ZH.get(r.get("selected"),"未识别")
            if not z["audit"]["passed"]:
                matrix+=f'<td class="bad">{c} · 待复核</td>'
            elif r["decision"]=="outside":
                matrix+=f'<td>{c} · 仅观察</td>'
            else:
                matrix+=f'<td class="ok">{c} · 抓放 {r["placement_error_mm"]:.3f} mm</td>'
        matrix+="</tr>"
    cards=""
    for z in s["rows"]:
        r=z["result"]
        pictures=""
        for name,caption in (("observe","观察"),("carry2","搬运"),("final","撤回")):
            path=folder/z["folder"]/(name+"_overview.jpg")
            if path.exists():
                data=base64.b64encode(path.read_bytes()).decode()
                pictures+=f'<figure><img alt="{caption}" src="data:image/jpeg;base64,{data}"><figcaption>{caption}</figcaption></figure>'
        cards+=f'<details><summary>场景 {z["scene"]} · {html.escape(z["text"])} · {"通过" if z["audit"]["passed"] else "复核"}</summary><p>{html.escape(r.get("reason") or "")}</p><article>{pictures}</article><p>{html.escape(" → ".join(r.get("commands",[])))}</p></details>'
    t=s["totals"]
    doc=f"""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Day 24 · 方位指令交叉验证</title>
<style>body{{font:16px/1.65 system-ui;color:#163449;background:#edf3f5;padding:15px;max-width:980px;margin:auto}}main{{background:white;padding:18px}}section{{overflow:auto}}table{{width:100%;border-collapse:collapse;white-space:nowrap}}th,td{{padding:8px;border:1px solid #dce5ea}}th{{color:white;background:#154058}}.ok{{background:#d8f5eb;color:#00694e}}.bad{{background:#ffe6d6;color:#8a3412}}article{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}figure{{margin:0}}img{{width:100%}}summary{{cursor:pointer;color:#046965}}details{{border-top:1px solid #d0dde2;padding:10px 0}}@media(max-width:700px){{article{{grid-template-columns:1fr}}}}</style>
<main><h1>三个方位，三种布局</h1><p>已记录 {t['completed']}/9 轮。正确选取 {t['selected_correct']} 轮，完成抓放 {t['placements_passed']}/3，正确拦截 {t['blocked_correctly']}/6。</p>
<section><table><tr><th>布局</th><th>最左</th><th>中间</th><th>最右</th></tr>{matrix}</table></section>
<p>中间指令来自 Day 23，最左、最右来自 Day 14B。每轮独立重建仿真并现场拍照，不再调用千问。仅观察指移动到观察位、张开夹爪后停止。放置通过要求包括水平误差不超过 15 mm，其中 {t['within_5mm']} 轮在 5 mm 内。</p>{cards}</main></html>"""
    (folder/"report.html").write_text(doc,encoding="utf8")

def main():
    parser=argparse.ArgumentParser(description="Day 24 · 仅运行 MuJoCo，复用既有意图")
    parser.add_argument("--check",action="store_true",help="只检查输入，不启动仿真")
    args=parser.parse_args()
    if sys.platform!="linux":
        raise RuntimeError("请在 WSL 终端运行。")
    os.umask(0o077)
    os.environ.pop("DASHSCOPE_API_KEY",None)
    engine=load_engine()
    root=engine.root_dir()
    tasks,sources=load_tasks(root.parent,engine)
    sources["day22"]=engine.offline(root)
    if engine.listening():
        raise RuntimeError("本地 8792 端口已占用，请先检查之前的仿真。")
    if args.check:
        print("DAY24 CHECK OK | 历史记录、脚本和本地环境检查通过。未启动仿真。")
        return
    parent=root.parent/"day24-output"
    parent.mkdir(exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"),dir=parent))
    path=folder/"matrix_summary.json"
    rows=[]
    s=dict(version=24,planned=9,api_calls=0,simulation_only=True,sources=sources,
           engine_sha256=ENGINE,script_sha256=sha(Path(__file__).read_bytes()),
           correction_mm=engine.CORRECTION,rows=rows,complete=False,totals=totals(rows))
    print("DAY24 | 回放三条意图，每轮重新拍照。无新模型请求。\n结果目录",folder,flush=True)
    engine.write_summary(path,s)
    # Each of three rounds through the layouts covers every selector once.
    schedule=[(i,ORDER[(i-1+j)%3]) for j in range(3) for i in (1,2,3)]
    for index,(i,k) in enumerate(schedule,1):
        text,intent,source=tasks[k]
        info=dict(pair=i,task_id=k,instruction=text,intent=intent,layout=engine.LAYOUTS[i-1],simulation_only=True)
        out=folder/f"trial_{index:02d}"
        out.mkdir()
        engine.write_summary(out/"scene.json",info)
        print(f"[{index}/9] 场景 {i} | {text}",flush=True)
        try:
            r=engine.episode(root,out,info)
            a=audit(r,i,k)
        except (KeyboardInterrupt,Exception) as ex:
            s.update(interrupted_trial=index,reason=engine.redact(str(ex))[:220])
            engine.write_summary(path,s)
            raise
        rows.append(dict(scene=i,selector=k,text=text,source=source,folder=out.name,result=r,audit=a))
        s["totals"]=totals(rows)
        critical=(r.get("status")=="error" or (a["expected_action"]=="outside" and a["attempted_beyond_observe"]))
        s["complete"]=len(rows)==9 and not critical
        engine.write_summary(path,s)
        report(folder,s)
        print("  复核", "通过" if a["passed"] else "未通过",r.get("decision"),r.get("reason",""),flush=True)
        if critical:
            raise RuntimeError(f"批次停止，请保留 {path} 及 {out.name}/run.log。")
        if index<9:
            time.sleep(.9)
    t=s["totals"]
    print("选取正确 %d/9 | 抓放通过 %d/3 | 正确拦截 %d/6 | 越界后仍接近 %d/6"%
          (t["selected_correct"],t["placements_passed"],t["blocked_correctly"],t["outside_motion_count"]))
    if t["placements_passed"]:
        print("通过轮次平均放置误差 %.3f mm | 其中不超过 5 mm 的有 %d 次"%(t["mean_placement_error_mm"],t["within_5mm"]))
    print("DAY24 OK" if t["passed"]==9 else "DAY24 CHECK","|",path,"| report.html")

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("已中断，保留已完成的记录。")
        sys.exit(130)
    except Exception as exc:
        print("DAY24 STOP |",exc)
        sys.exit(1)
