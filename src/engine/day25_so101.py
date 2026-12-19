#!/usr/bin/env python3
"""Day 25. Offline audit of a Day 24 run and injected camera failure tests.
No MuJoCo, API, hardware or live CLI. Only test files and new reports are written.
"""
from pathlib import Path
import argparse, hashlib, html, importlib.util, json, math, statistics, sys, tempfile, time
from unittest.mock import patch

BASE=Path(__file__).resolve().parent
HASH23="47952af7df13ded3f6ea3b3386863a861fee9e55f8d09c7b54e30777b17c5f5f"
HASH24="62464a0c40100a2f72978f07cbb6f67149c35a98a3e04ddcc20f9582e3f14474"
REPORT="9ae703cbbf1efd0837a0267c4fe689d7a04929dd57e9a0a5481e4cfc61eddd4d"
C={"red":"红","green":"绿","purple":"紫"}
P={"left":"最左","middle":"中间","right":"最右"}
ORDER={1:["purple","green","red"],2:["green","red","purple"],3:["red","purple","green"]}

def require(test,why):
    if not test:
        raise ValueError(why)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def read(p):
    return json.loads(p.read_text(encoding="utf-8"))

def engine():
    path=BASE/"day23_so101.py"
    require(path.is_file() and sha(path)==HASH23,"请保留运行成功的原版 day23_so101.py。")
    spec=importlib.util.spec_from_file_location("offline_so101",path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def locate(arg):
    if arg:
        path=Path(arg).expanduser().resolve()
        return path.parent if path.is_file() else path
    root=BASE/"day24-output"
    found=[p.parent for p in root.glob("*/matrix_summary.json")]
    matching=[p for p in found if (p/"report.html").is_file() and sha(p/"report.html")==REPORT]
    if matching:
        return sorted(matching)[-1]
    known=[p for p in found if p.name.startswith("20261219-092521-")]
    if len(known)==1:
        return known[0]
    if len(found)==1:
        return found[0]
    raise ValueError("无法唯一选取批次，请在命令后追加 --run day24-output/批次目录名。")

def injection(e,jpeg):
    # Real Day 23 retry code, stubbed camera reads. Skip delay only in these tests.
    tests=[
        ("首次成功",["ok"],True,"ok"),
        ("预热 504 后恢复",["504","ok"],True,"ok"),
        ("两次临时失败后恢复",["timeout","503","ok"],False,"ok"),
        ("JPEG 截断后重取",["truncated","ok"],False,"ok"),
        ("400 不重试",["400"],False,"CameraError"),
        ("预热连续 504",["504"]*3,True,"StartupCameraTimeout"),
        ("观察时连续 504",["504"]*3,False,"CameraError")]
    results=[]
    for title,seq,preflight,expected in tests:
        with tempfile.TemporaryDirectory(prefix="so101_camera_test_") as tmp:
            work=Path(tmp);dest=work/"frame.jpg";calls=[];delays=[]
            def fake(*args,**opts):
                require(args[:4]==("camera","snapshot","sim_overview","--out"),"出现非取图请求")
                path=Path(args[4])
                require(path.parent==work and path!=dest and path not in calls,"测试文件路径异常")
                mode=seq[len(calls)]
                calls.append(path)
                path.write_bytes(jpeg if mode=="ok" else b"\xff\xd8incomplete")
                if mode in ("ok","truncated"):
                    return 0,"",""
                if mode=="timeout":
                    return 124,"","timeout"
                return 1,"",json.dumps({"error":{"status":int(mode)}})
            actual="ok"
            with patch.object(e.time,"sleep",side_effect=delays.append),patch.object(e,"say",lambda *a:None):
                try:
                    e.camera_request(work,work,fake,lambda:None,lambda v:v,
                        "preflight" if preflight else "observe",dest,physics=False,preflight=preflight)
                except e.CameraError as ex:
                    actual=type(ex).__name__
            events=[json.loads(line) for line in (work/"cameras.log").read_text().splitlines()]
            ok=(actual==expected and len(calls)==len(seq) and delays==[1.5,3.0][:len(seq)-1]
                and [v["attempt"] for v in events]==list(range(1,len(seq)+1))
                and [v["ok"] for v in events]==[k=="ok" for k in seq]
                and (dest.read_bytes()==jpeg if expected=="ok" else not dest.exists())
                and not any(f.exists() for f in calls))
            results.append(dict(name=title,expected=expected,observed=actual,requests=len(calls),delays_s=delays,passed=ok))
    return results

def camera_history(folder):
    # Each call starts with attempt 1, even if two successive calls use the same label.
    groups=[]
    for sub in (folder/"startup_01",folder):
        if not sub.is_dir():
            continue
        active=None
        lines=(sub/"cameras.log").read_text(encoding="utf8").splitlines()
        for line in lines:
            if not line.strip():
                continue
            evt=json.loads(line)
            n=evt["attempt"]
            if n==1:
                require(active is None,"上一条取图记录没有成功结束")
                active=dict(label=evt["label"],startup=sub!=folder,tries=0,recovered=False,failed=False,errors=[])
                groups.append(active)
            require(active and active["label"]==evt["label"] and active["tries"]+1==n and n<=3,"取图日志序号异常")
            active["tries"]=n
            if evt["ok"]:
                active["recovered"]=n>1
                active=None
            else:
                msg=str(evt.get("detail",""))
                active["errors"].append("504" if "504" in msg else "other")
        if active is not None:
            active["failed"]=True
            require(sub!=folder and active["tries"]==3 and active["label"]=="preflight","最后一次取图未恢复")
    require(groups and groups[0]["label"]=="preflight","缺少预热记录")
    return dict(requests=sum(z["tries"] for z in groups),retries=sum(z["tries"]-1 for z in groups),
                failures_504=sum(z["errors"].count("504") for z in groups),
                recovered_calls=sum(z["recovered"] for z in groups),restarts=int((folder/"startup_01").is_dir()),
                issues=[z for z in groups if z["errors"]])

def audit_trial(e,base,row,index):
    scene=row["scene"];key=row["selector"];color=ORDER[scene][list(P).index(key)]
    folder=base/f"trial_{index:02d}"
    require(row["folder"]==folder.name,"轮次与子目录不匹配")
    info=read(folder/"scene.json");log=read(folder/"summary.json")
    require(info["pair"]==scene and info["intent"]=={"kind":"position","value":key} and
            info["instruction"]==row["text"]==log["instruction"] and info["layout"]==e.LAYOUTS[scene-1],"场景或意图不符")
    for prefix,label in (("first_frame","observe"),("second_frame","verify")):
        frame=log[prefix]
        require(frame["sha256"]==sha(folder/(label+"_overview.jpg")),"观察图像哈希不符")
        order=sorted(C,key=lambda c:frame["objects"][c]["center_px"][0])
        require(order==ORDER[scene],"画面排序不符")
    r=row["result"]
    replay=e.assess(folder,info,"")
    require(replay["status"]=="pass" and replay=={k:v for k,v in r.items() if k!="camera"},"本地复算与汇总不一致")
    require(replay["selected"]==color and replay["gate"]["left_to_right"]==ORDER[scene],"目标颜色不匹配")
    x,y=replay["observed_centers_mm"][color][:2]
    allowed=237<=x<=254 and 24<=y<=44
    require(r["decision"]==("allow" if allowed else "outside"),"目标在区内外的判断不符")
    commands=replay["commands"]
    require(commands==[a["stage"] for a in log["stages"]] and commands[0]=="observe","动作日志阶段不匹配")
    require(len(commands)==len(set(commands)),"同名阶段重复，需复查")
    err=None
    if allowed:
        require(all(k in commands for k in ("grip","lift","carry1","carry2","place","open","final")),"搬运记录不完整")
        err=math.dist(replay["final_mm"][:2],(245.,-25.))
        require(math.isclose(err,r["placement_error_mm"],abs_tol=1e-7) and err<=15,"落点核对未通过")
    else:
        require(commands==["observe"] and replay["final_mm"] is None,"越界后仍有动作")
    hist=camera_history(folder)
    require(e.camera_stats(folder)==r["camera"] and hist["requests"]==r["camera"]["requests"]
            and hist["retries"]==r["camera"]["retries"],"相机日志与汇总不一致")
    return dict(trial=index,scene=scene,selector=key,color=color,decision=r["decision"],commands=commands,
                placement_error_mm=err,camera=hist,checkpoints=r["checkpoints"],passed=True)

def audit(e,base):
    p=base/"matrix_summary.json"
    s=read(p)
    require(s["version"]==24 and s["complete"] and len(s["rows"])==9 and s["api_calls"]==0 and
            s["engine_sha256"]==HASH23 and s["script_sha256"]==HASH24 and s["simulation_only"],"Day 24 版本、批次或脚本哈希不符")
    require({(r["scene"],r["selector"]) for r in s["rows"]}=={(i,k) for i in ORDER for k in P},"九种组合不完整")
    rows=[]
    for i,r in enumerate(s["rows"],1):
        try:
            v=audit_trial(e,base,r,i)
        except Exception as exc:
            raise ValueError(f"第 {i} 轮复核中止：{exc}") from exc
        rows.append(v)
        print("第 %d 轮 | %s | 取图请求 %d，重试 %d，504 记录 %d"%(i,v["decision"],v["camera"]["requests"],v["camera"]["retries"],v["camera"]["failures_504"]))
    errs=[r["placement_error_mm"] for r in rows if r["decision"]=="allow"]
    require(len(errs)==3,"抓放次数不符")
    stats=dict(completed=9,selected_correct=9,passed=9,placements_passed=3,blocked_correctly=6,outside_motion_count=0,
               mean_placement_error_mm=statistics.mean(errs),max_placement_error_mm=max(errs),
               within_5mm=sum(x<=5 for x in errs))
    require(all(math.isclose(s["totals"][k],v,abs_tol=1e-7) for k,v in stats.items()),"批次统计复核未通过")
    cameras={key:sum(v["camera"][key] for v in rows) for key in ("requests","retries","failures_504","recovered_calls","restarts")}
    return dict(batch=base.name,matrix_sha256=sha(p),rows=rows,totals=stats,cameras=cameras)

def render(out,s):
    t=s["history"]["totals"];c=s["history"]["cameras"]
    body=""
    for row in s["history"]["rows"]:
        v=row["camera"];err=row["placement_error_mm"]
        result="仅观察" if err is None else f"抓放 {err:.3f} mm"
        body+=f'<tr><td>{row["trial"]}</td><td>{row["scene"]} · {P[row["selector"]]} · {C[row["color"]]}</td><td>{result}</td><td>{v["requests"]}</td><td>{v["retries"]}</td><td>{v["failures_504"]}</td></tr>'
    tests="".join('<tr><th>'+html.escape(d["name"])+'</th><td>'+str(d["requests"])+'</td><td>'+html.escape(d["observed"])+'</td><td>'+("符合预期" if d["passed"] else "需复查")+'</td></tr>' for d in s["tests"])
    doc=f"""<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Day 25 相机异常恢复</title>
<style>body{{color:#173849;background:#edf4f5;font:16px/1.6 system-ui;max-width:930px;margin:auto;padding:20px}}table{{border-collapse:collapse;width:100%;background:white;white-space:nowrap}}th,td{{padding:7px 10px;text-align:left;border-bottom:1px solid #d9e2ea}}th{{background:#15455a;color:white}}div{{overflow:auto}}</style>
<h1>相机重试与动作记录复核</h1><p>Day 24 的三次抓放平均误差 {t["mean_placement_error_mm"]:.3f} mm，六次越界均仅观察。共有 {c["requests"]} 次取图请求、{c["retries"]} 次追加尝试、{c["failures_504"]} 条含 504 的失败记录。{c["recovered_calls"]} 次取图调用经重试恢复，预热后重新启动仿真 {c["restarts"]} 次。</p>
<div><table><tr><th>轮次</th><th>场景与目标</th><th>结果</th><th>请求</th><th>重试</th><th>504</th></tr>{body}</table></div>
<h2>单独注入相机故障</h2><p>使用原取图函数和模拟相机响应。连续失败时，按预期停止也算通过。测试跳过真实等待，未测试完整服务重启。</p>
<div><table><tr><th>测试场景</th><th>请求数</th><th>函数结果</th><th>判定</th></tr>{tests}</table></div>
<p>本次离线核验不发送机器人动作或 API 请求。动作复核以已有日志为准。</p></html>"""
    (out/"report.html").write_text(doc,encoding="utf-8")

def main():
    parser=argparse.ArgumentParser(description="Day 25 · 仅离线复核")
    parser.add_argument("--run",help="指定 Day 24 批次目录")
    args=parser.parse_args()
    e=engine()
    base=locate(args.run)
    print("DAY25 | 离线读取",base)
    history=audit(e,base)
    jpeg=(base/"trial_01"/"observe_overview.jpg").read_bytes()
    tests=injection(e,jpeg)
    n=sum(v["passed"] for v in tests)
    print("历史记录复核 9/9 | 取图失败中含 504 的记录 %d 条，重试恢复 %d 次取图调用"%(history["cameras"]["failures_504"],history["cameras"]["recovered_calls"]))
    print(f"模拟相机测试 {n}/{len(tests)}")
    parent=BASE/"day25-output";parent.mkdir(exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"),dir=parent))
    data=dict(version=25,api_calls=0,motion_sent=False,simulation_started=False,history=history,tests=tests,
              tests_passed=n,passed=n==len(tests),script_sha256=sha(Path(__file__)))
    p=folder/"recovery_audit.json"
    e.write_summary(p,data)
    render(folder,data)
    print("DAY25 OK" if data["passed"] else "DAY25 CHECK","|",p,"| report.html")

if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print("DAY25 STOP |",exc)
        sys.exit(1)
