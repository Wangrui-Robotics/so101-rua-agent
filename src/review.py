"""Recompute the published metrics with the original engine. Standard library only."""
import base64
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'evidence'
ENGINE = ROOT / 'src' / 'engine'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root=ROOT):
    manifest = load(root / 'manifest.json')
    require(manifest.get('version') == 1 and len(manifest['files']) >= 10, '清单格式错误')
    for rel, digest in manifest['files'].items():
        path = root / rel
        require(path.resolve().is_relative_to(root) and path.is_file() and
                not path.is_symlink() and sha(path) == digest, '文件缺失或已变化 ' + rel)
    return len(manifest['files'])


def engine():
    spec = importlib.util.spec_from_file_location('project_engine', ENGINE / 'day26_so101.py')
    wrapper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wrapper)
    return wrapper, wrapper.module(23), wrapper.module(24), wrapper.module(25)


def records():
    return [load(EVIDENCE / f) for f in ('validation_summary.json', 'recovery_audit.json',
          'project_summary.json', 'day23-output/reference/agent_summary.json')]


def validate(wrapper, e, m, a, vision, audit, summary, live):
    require(summary['version'] == 26 and summary['mode'] == 'check' and
            summary['passed'] is True and summary['rerun_audit'] is True and
            summary['simulation_started'] is False and summary['api_calls'] == 0 and
            summary['commands_sent'] == 0, '历史运行模式不一致')
    require(summary['modules'] == {str(k): v for k,v in wrapper.HASHES.items()} and
            summary['script_sha256'] == sha(ENGINE/'day26_so101.py'), '脚本版本不符')
    computed = wrapper.summarize(e, m, a, vision, live, audit)
    require(all(summary[k] == val for k,val in computed.items()), '复算与项目汇总不同')
    hist = computed['history']
    for row in hist['rows']:
        if row['decision'] == 'allow':
            require(math.isfinite(row['placement_error_mm']), '放置误差无效')
        else:
            require(row['commands'] == ['observe'], '越界后出现额外动作')
    require(hist['totals']['completed'] == len(hist['rows']), '总轮数不符')
    return computed


def check():
    count = verify()
    wrapper, e, m, a = engine()
    require(sha(EVIDENCE / 'validation_summary.json') == e.VALIDATION_SHA, '校正数据不匹配')
    tasks, _ = m.load_tasks(EVIDENCE, e)
    data = validate(wrapper, e, m, a, *records())
    html = (ROOT / 'reports/project.html').read_text(encoding='utf8')
    images = [base64.b64decode(x, validate=True) for x in
              re.findall(r'src="data:image/jpeg;base64,([^"]+)"', html)]
    require(len(images) == 16 and all(b.startswith(b'\xff\xd8') and b.endswith(b'\xff\xd9')
            for b in images), '报告内嵌画面不完整')
    # The cover is followed by three successful trials (3 frames each), then trial 1.
    require(a.injection(e, images[10]) == data['tests'], '相机故障测试未复现')
    t = data['history']['totals']
    print(f"CHECK OK | 清单 {count} 项 | 内嵌画面 {len(images)} 张 | 保存的意图 {len(tasks)} 条")
    print("视觉判断 %d/24 | 历史抓放 %d/3 | 越界拦截 %d/6 | 平均误差 %.3f mm | 相机测试 %d/7" %
          (data['vision']['matched']['correct'], t['placements_passed'], t['blocked_correctly'],
           t['mean_placement_error_mm'], len(data['tests'])))
    return data, tasks


def select(data, scene, position):
    row, = [r for r in data['history']['rows'] if r['scene'] == scene and r['selector'] == position]
    return row
