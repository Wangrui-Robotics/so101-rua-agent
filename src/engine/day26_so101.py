#!/usr/bin/env python3
"""Unified entry for the SO-101 WSL simulation project. Default: offline check.
Companion files: the original Day 23, 24 and 25 scripts in this directory.
"""
import argparse
import base64
import hashlib
import html
import importlib.util
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

BASE=Path(__file__).resolve().parent
HASHES={
    23:"47952af7df13ded3f6ea3b3386863a861fee9e55f8d09c7b54e30777b17c5f5f",
    24:"62464a0c40100a2f72978f07cbb6f67149c35a98a3e04ddcc20f9582e3f14474",
    25:"0e141610339d659d58ac5cb4b8a7e1731244328d8cbc5ffa42b13cfb33a2d85b"}
COLOR={"green":"绿","red":"红","purple":"紫"}
POS={"left":"最左","middle":"中间","right":"最右"}

def require(condition,msg):
    if not condition:
        raise ValueError(msg)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def module_path(day):
    p=BASE/f"day{day}_so101.py"
    require(p.is_file(),f"缺少 {p.name}，请放在统一入口旁。")
    require(sha(p)==HASHES[day],f"{p.name} 与之前通过验证的版本不一致，请核对原文件。")
    return p

def module(day):
    spec=importlib.util.spec_from_file_location(f"so101_d{day}",module_path(day))
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def find_result(day,name,digest=None):
    files=sorted((BASE/f"day{day}-output").glob("*/"+name),reverse=True)
    for p in files:
        if digest is None or sha(p)==digest:
            return p,json.loads(p.read_bytes())
    raise ValueError(f"未找到匹配的 day{day}-output/*/{name}，请保留原始记录。")

def destination():
    parent=BASE/"day26-output"
    parent.mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"),dir=parent))

def summarize(e,m,a,vis,agent,audit):
    require(vis["complete"] and vis["version"]==22 and vis["primary"]=="matched" and
            tuple(-x for x in vis["calibration"]["color"]["green"])==e.CORRECTION,"Day 22 校正信息不匹配")
    vision={}
    for k in ("raw","matched","pooled","color"):
        errs=[]; correct=0
        for z in vis["rows"]:
            real=z["true_xy_mm"]
            est=z["prediction"]["estimates"][k]
            require(len(real)==len(est)==2,"Day 22 帧数不符")
            errs.append(statistics.mean(math.dist(i,j) for i,j in zip(real,est)))
            def inside(xy):
                x,y=xy
                return 237<=x<=254 and 24<=y<=44
            correct+=all(inside(i)==inside(j) for i,j in zip(real,est))
        require(len(errs)==24 and correct==vis["overall"][k]["correct"] and
                math.isclose(statistics.mean(errs),vis["overall"][k]["mean_mm"]),"Day 22 位置或分类汇总不符")
        vision[k]=dict(mean_mm=statistics.mean(errs),correct=correct)
    agent_r=agent["result"]
    require(agent["script_sha256"]==HASHES[23] and agent["validation_sha256"]==e.VALIDATION_SHA and
            agent["status"]=="ok" and agent_r["gate"]["left_to_right"][1]==agent_r["selected"]=="green"
            and agent["intent"]=={"kind":"position","value":"middle"} and all(agent_r["checks"].values()),"Day 23 记录不符")
    place=math.dist(agent_r["final_mm"][:2],e.TARGET_XY)
    require(math.isclose(place,agent_r["placement_error_mm"]),"Day 23 落点不符")
    require(audit["script_sha256"]==HASHES[25] and audit["version"]==25 and audit["passed"],"Day 25 未通过或脚本不同")
    hist=audit["history"];rows=hist["rows"];t=hist["totals"]
    require(len(rows)==9 and {r["trial"] for r in rows}==set(range(1,10)) and
            {(r["scene"],r["selector"]) for r in rows}=={(i,k) for i in (1,2,3) for k in POS},"Day 24 组合缺失或重复")
    errs=[]
    for r in rows:
        c,decision=m.REFERENCE[r["scene"]][r["selector"]]
        require(r["passed"] and r["decision"]==decision and r["color"]==c,"目标或决策不符")
        cmd=r["commands"]
        if decision=="outside":
            require(cmd==["observe"] and r["placement_error_mm"] is None,"越界轮次出现额外动作")
        else:
            require(cmd[0]=="observe" and cmd[-1]=="final" and
                    all(step in cmd for step in ("grip","lift","carry1","carry2","place","open")),"缺少抓放阶段")
            err=r["placement_error_mm"]
            require(0<=err<=15,"放置误差异常")
            errs.append(err)
    require(len(errs)==3 and t["selected_correct"]==t["passed"]==9 and t["blocked_correctly"]==6 and
            t["placements_passed"]==3 and t["outside_motion_count"]==0 and
            math.isclose(statistics.mean(errs),t["mean_placement_error_mm"]) and
            math.isclose(max(errs),t["max_placement_error_mm"]) and
            sum(x<=5 for x in errs)==t["within_5mm"],"Day 24 统计不符")
    for key in ("requests","retries","failures_504","recovered_calls","restarts"):
        require(hist["cameras"][key]==sum(r["camera"][key] for r in rows),"相机统计不符 "+key)
    tests=audit["tests"]
    require(len(tests)==audit["tests_passed"]==7 and all(r["passed"] and r["expected"]==r["observed"] for r in tests),"相机测试未全部通过")
    return dict(vision=vision,live=dict(instruction=agent["instruction"],intent=agent["intent"],model=agent["returned_model"],
           selected=agent_r["selected"],request_s=agent["request_s"],tokens=agent["usage"]["total_tokens"],
           placement_error_mm=place),history=hist,tests=tests)

def check():
    e,m,a=[module(i) for i in (23,24,25)]
    print("脚本版本检查通过 | Day 23、24、25")
    f22,vis=find_result(22,"validation_summary.json",e.VALIDATION_SHA)
    f23,live=find_result(23,"agent_summary.json",m.DAY23)
    f25,rec=find_result(25,"recovery_audit.json")
    tasks,sources=m.load_tasks(BASE,e)
    data=summarize(e,m,a,vis,live,rec)
    hist=data["history"]
    name=hist["batch"]
    require(Path(name).name==name and name not in (".",".."),"原始批次名称异常")
    batch=BASE/"day24-output"/name
    require((batch/"matrix_summary.json").is_file(),"未找到 Day 24 原始批次 "+name)
    require(sha(batch/"matrix_summary.json")==hist["matrix_sha256"],"Day 24 汇总与审计记录不一致")
    print("正在复查图像哈希、动作阶段和相机日志。")
    require(a.audit(e,batch)==hist,"原始记录与 Day 25 复核结果不同")
    require(a.injection(e,(batch/"trial_01"/"observe_overview.jpg").read_bytes())==data["tests"],"相机测试未能复现")
    sources.update(day22=f22.parent.name,day23=f23.parent.name,day24=name,day25=f25.parent.name)
    data.update(version=26,mode="check",script_sha256=sha(Path(__file__)),modules=HASHES,
                batches=sources,api_calls=0,simulation_started=False,commands_sent=0,
                rerun_audit=True,passed=True)
    folder=destination()
    write_report(folder/"report.html",data,batch,f23.parent)
    e.write_summary(folder/"project_summary.json",data)
    t=hist["totals"]; c=hist["cameras"]
    print("视觉复算 %d/24 | 历史抓放 %d/3 | 越界拦截 %d/6 | 相机测试 7/7"%(
        data["vision"]["matched"]["correct"],t["placements_passed"],t["blocked_correctly"]))
    print("历史取图 %d 次 | 重试 %d 次 | 平均放置误差 %.3f mm"%(c["requests"],c["retries"],t["mean_placement_error_mm"]))
    print("DAY26 OK | 本次未启动仿真，未请求模型。")
    print(folder/"project_summary.json","| report.html")

def demo(scene,selector):
    e,m=module(23),module(24)
    root=e.root_dir()
    require(root.parent==BASE,"脚本应与 rua-4ca79208 在同一层目录。")
    require(not e.listening(),"仿真端口 8792 正在使用。")
    e.offline(root)
    tasks,sources=m.load_tasks(BASE,e)
    text,intent,source=tasks[selector]
    out=destination();trial=out/"scene";trial.mkdir()
    info=dict(pair=scene,task_id=selector,instruction=text,intent=intent,
              layout=e.LAYOUTS[scene-1],simulation_only=True)
    e.write_summary(trial/"scene.json",info)
    print("演示 | 场景",scene,"|",text,"| 使用已保存的意图，不请求语言模型。")
    print("结果目录",out)
    r=e.episode(root,trial,info)
    audit=m.audit(r,scene,selector)
    status=("ok" if r["decision"]=="allow" else "blocked") if audit["passed"] else "check"
    data=dict(version=26,mode="demo",simulation_only=True,scene=scene,instruction=text,source=source,
              sources=sources,api_calls=0,intent=intent,result=r,audit=audit,status=status,reason=r["reason"] or
              ("按计划仅执行观察。" if status=="blocked" else "复用千问历史意图，重新拍摄仿真画面。"))
    e.write_summary(out/"demo_summary.json",data)
    e.render(out,data)
    print("DAY26 DEMO",status.upper(),"|",out/"demo_summary.json","| report.html")
    return 0 if audit["passed"] else 1

def main():
    cli=argparse.ArgumentParser(description="SO-101 统一入口。默认仅离线检查。")
    sub=cli.add_subparsers(dest="command")
    sub.add_parser("check",help="离线复核并生成项目报告，不请求模型")
    d=sub.add_parser("demo",help="复用历史意图，启动一轮 MuJoCo 仿真")
    d.add_argument("--scene",type=int,choices=(1,2,3),default=1)
    d.add_argument("--position",choices=list(POS),default="middle")
    l=sub.add_parser("live",help="一条新中文指令，调用一次千问，可能收费")
    l.add_argument("--scene",type=int,choices=(1,2,3),default=1)
    sub.add_parser("matrix",help="重跑九轮 MuJoCo 交叉验证")
    a=sub.add_parser("audit",help="重新审计指定或最近的完整九轮实验")
    a.add_argument("--run",help="指定 day24-output 下的批次目录")
    opts=cli.parse_args()
    os.umask(0o077)
    os.chdir(BASE)
    if opts.command!="live":
        os.environ.pop("DASHSCOPE_API_KEY",None)
    if opts.command in (None,"check"):
        check()
        return 0
    if opts.command=="demo":
        return demo(opts.scene,opts.position)
    if opts.command=="live":
        print("在线模式 | 仅指令和分类提示发送至百炼，可能产生费用。空指令退出。",flush=True)
        args=[module_path(23),"--scene",str(opts.scene)]
    elif opts.command=="matrix":
        module_path(23)
        args=[module_path(24)]
    else:
        module_path(23)
        if opts.run:
            path=Path(opts.run).expanduser()
        else:
            path=None
            for f in sorted((BASE/"day24-output").glob("*/matrix_summary.json"),reverse=True):
                if json.loads(f.read_bytes()).get("complete") is True:
                    path=f.parent
                    break
            require(path is not None,"未找到完整的 Day 24 批次。")
        args=[module_path(25),"--run",str(path)]
    return subprocess.run([sys.executable,*args],cwd=BASE).returncode

def write_report(file,data,batch,live_folder):
    def image(path,alt):
        if not path.is_file():
            return '<span>缺少本轮截图</span>'
        b=path.read_bytes()
        require(b.startswith(b"\xff\xd8") and b.endswith(b"\xff\xd9"),"图像不完整 "+path.name)
        return f'<img alt="{alt}" src="data:image/jpeg;base64,{base64.b64encode(b).decode()}">'
    h=data["history"];t=h["totals"];cam=h["cameras"];live=data["live"]
    v=data["vision"];raw=v["raw"]["mean_mm"];final=v["matched"]["mean_mm"]
    cover=image(live_folder/"scene"/"carry2_overview.jpg","Day 23 夹持绿块并搬运")
    matrix=cards=tests=log=""
    for i in range(1,4):
        matrix+=f"<tr><th>场景 {i}</th>"
        for key in POS:
            r=next(z for z in h["rows"] if z["scene"]==i and z["selector"]==key)
            n=r["trial"];k=COLOR[r["color"]]
            placed=r["decision"]=="allow"
            result="抓放 %.3f mm"%r["placement_error_mm"] if placed else "仅观察"
            matrix+=f'<td><a href="#trial{n}" class="{"pick" if placed else "stop"}">{k}块 · {result}</a></td>'
        matrix+="</tr>"
    for r in sorted(h["rows"],key=lambda a:(a["decision"],a["trial"])):
        n=r["trial"];vdir=batch/f"trial_{n:02d}"
        pics=""
        for tag,name in (("observe","观察"),("carry2","搬运"),("final","撤回")):
            if tag!="observe" and r["decision"]!="allow":
                continue
            pics+=f'<figure>{image(vdir/(tag+"_overview.jpg"),name)}<figcaption>{name}</figcaption></figure>'
        status="放置误差 %.3f mm"%r["placement_error_mm"] if r["decision"]=="allow" else "目标越界，观察后停止"
        title=f'第 {n} 轮　场景 {r["scene"]} · {POS[r["selector"]]} · {COLOR[r["color"]]}块'
        cards+=f'<article id="trial{n}"><h3>{title}</h3><p>{status}</p><div class="pictures">{pics}</div><small>{html.escape(" → ".join(r["commands"]))}</small><a href="#matrix" class="back">返回矩阵 ↑</a></article>'
    for r in h["rows"]:
        c=r["camera"]
        msg="；".join(f'{html.escape(a["label"])} 第 {a["tries"]} 次{"恢复" if a["recovered"] else "未恢复"}' for a in c["issues"]) or "首次成功"
        log+=f'<tr><td>{r["trial"]}</td><td>{c["requests"]}</td><td>{c["retries"]}</td><td>{c["failures_504"]}</td><td>{msg}</td></tr>'
    for z in data["tests"]:
        outcome={"ok":"取图成功","CameraError":"停止取图","StartupCameraTimeout":"报告预热超时"}[z["observed"]]
        tests+=f'<tr><td>{html.escape(z["name"])}</td><td>{z["requests"]}</td><td>{outcome}</td><td>{"符合预期" if z["passed"] else "需复查"}</td></tr>'
    vis=""
    for k,lab in (("raw","原始定位"),("matched","固定绿色参数"),("pooled","三色合并"),("color","按颜色校正")):
        a=v[k]
        vis+=f'<tr><td>{lab}</td><td>{a["mean_mm"]:.4f} mm</td><td>{a["correct"]}/24</td></tr>'
    html_doc="""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SO-101 · 中文指令抓放实验</title>
<style>
*{box-sizing:border-box}body{font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;margin:0;color:#163449;background:#f0f4f7;font-variant-numeric:tabular-nums}
main{max-width:1080px;margin:18px auto;background:white;padding:30px 38px;border-radius:14px}header,nav{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}header{padding-bottom:16px;color:#0b685e;border-bottom:2px solid #0c7067;font-weight:700;letter-spacing:1px}nav a,.back{color:#176557;text-decoration:none;font-size:14px}nav a:hover,.back:hover{text-decoration:underline}
.hero{display:grid;grid-template-columns:1fr 48%;gap:25px;align-items:center;margin:22px 0}.hero img{border-radius:10px}h1{font-size:clamp(24px,3.3vw,37px);line-height:1.3;margin:9px 0 12px;letter-spacing:-.5px}h2{font-size:22px;margin:24px 0 7px}h3{margin:0;color:#125e5a}p{margin:6px 0 12px}img{display:block;width:100%}small,footer{color:#4c6879;font-size:14px}em{color:#0a7564;font-style:normal;font-weight:700}blockquote{margin:16px 0;padding:9px 15px;background:#e7f5f1;border-left:4px solid #12826c;font-weight:bold}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);padding:16px 20px;color:white;background:#11374c;border-radius:12px;gap:15px;font-size:14px}.metrics b{font-size:28px;display:block;color:#9fead6}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:15px;white-space:nowrap}th,td{border-bottom:1px solid #dce5ea;padding:8px;text-align:left}th{background:#eaf1f4}
#matrix td{padding:3px}#matrix th{text-align:center}#matrix a{display:block;padding:12px 6px;text-align:center;text-decoration:none;border-radius:5px}#matrix a:hover,#matrix a:focus{outline:2px solid #168270;outline-offset:-2px}.pick{background:#d7f3e9;color:#086456;font-weight:700}.stop{background:#f1f4f6;color:#456173}
details{margin:16px 0}summary{cursor:pointer;color:#11685e;font-weight:bold}article{margin:16px 0;padding:15px;border:1px solid #dce5ea;border-radius:10px;break-inside:avoid}article:target{background:#f0faf7;border-color:#17806d}.pictures{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}figure{margin:0}figcaption{text-align:center;font-size:13px}article small{overflow-wrap:anywhere}.back{display:block;text-align:right}footer{margin-top:20px;padding-top:12px;border-top:1px solid #dce5ea}
@media(max-width:720px){main{margin:0;padding:16px}.hero,.metrics,.pictures{grid-template-columns:1fr;gap:10px}.metrics div{display:flex;align-items:center;justify-content:space-between}.metrics b{font-size:19px}nav a{font-size:13px}th,td{font-size:14px}}
@media print{main{margin:0;padding:0}body{background:white}nav,.back{display:none}.metrics,.pick,.stop{print-color-adjust:exact}tr,article{break-inside:avoid}td,th{font-size:12px;padding:4px}}
</style></head>"""
    html_doc+=f"""<body><main><header>SO-101　/　MuJoCo × RUA<nav><a href="#vision">视觉定位</a><a href="#matrix">指令矩阵</a><a href="#cam">恢复测试</a><a href="#frames">仿真画面</a></nav></header>
<div class="hero"><div><em>DAY 23　·　单条在线指令</em><h1>从中文指令到机械臂抓放</h1><blockquote>{html.escape(live["instruction"])}</blockquote>
<p>千问将指令解析为“中间”。仿真画面中从左到右为紫、绿、红，机械臂选中绿块并将它搬到目标区。此轮放置误差 {live['placement_error_mm']:.3f} mm。</p>
<small>Qwen3.8-Flash · 单次请求 {live["request_s"]:.3f} 秒 · {live["tokens"]} tokens。右图来自这次仿真。</small></div>{cover}</div>
<div class="metrics"><div>Day 24 · 方位选择<b>{t["selected_correct"]}/9</b></div><div>区内抓放平均误差<b>{t["mean_placement_error_mm"]:.3f} mm</b></div><div>仅观察后停止<b>{t["blocked_correctly"]}/6</b></div></div>
<h2 id="vision">01　视觉定位与区域判断</h2><p>Day 22 在 8 个新坐标各测三色。固定校正使平均水平定位误差降低 {100*(1-final/raw):.2f}%。每轮两帧算一个样本，24 轮均只拍照。</p>
<div class="scroll"><table><tr><th>校正方式</th><th>平均水平定位误差</th><th>区域判断正确</th></tr>{vis}</table></div>
<h2>02　三种布局，三条方位指令</h2><p>Day 24 复用 Day 14B 和 Day 23 保存的意图。每轮重新启动仿真并拍照。点击下表单元格查看对应画面和动作。</p>
<div class="scroll"><table id="matrix"><tr><th>布局</th><th>最左</th><th>中间</th><th>最右</th></tr>{matrix}</table></div>
<p>三次抓放中最大误差 {t['max_placement_error_mm']:.3f} mm，{t["within_5mm"]} 次在 5 mm 内。越界时只移到观察位并张开夹爪，未改抓其他方块。</p>
<h2 id="cam">03　相机超时与恢复</h2><p>Day 25 离线核对了九轮历史记录。共 {cam['requests']} 次取图请求，含 {cam['retries']} 次重试。出现 {cam['failures_504']} 条 504 记录，{cam['recovered_calls']} 次取图调用在重试后成功，启动阶段重启 {cam['restarts']} 次。</p>
<details open><summary>九轮历史取图记录</summary><div class="scroll"><table><tr><th>轮次</th><th>请求</th><th>重试</th><th>504</th><th>结果</th></tr>{log}</table></div></details>
<details open><summary>七项独立的模拟相机测试</summary><p>用预设响应测试原取图函数。遇到不可重试错误或达到重试上限时，正确停止算作通过。</p><div class="scroll"><table><tr><th>条件</th><th>请求</th><th>实际行为</th><th>判定</th></tr>{tests}</table></div></details>
<h2 id="frames">04　Day 24 逐轮证据</h2>{cards}
<footer>仅限 SO-101 固定仿真场景。在线语言解析、九轮历史意图回放、视觉验证和相机故障测试分别统计。以上记录无法推算真实机械臂的性能或安全性。</footer></main></body></html>"""
    file.write_text(html_doc,encoding="utf-8")

if __name__=="__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("已中断。")
        sys.exit(130)
    except Exception as exc:
        print("DAY26 STOP |",exc)
        sys.exit(1)
