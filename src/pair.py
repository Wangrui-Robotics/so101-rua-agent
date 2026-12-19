"""Check the two recorded MuJoCo runs independently of the nine-case benchmark."""
import math
import re
import review

PLAN = ('observe hover align lower grip tighten lift carry1 carry2 place '
        'loosen open withdraw clear final').split()


def validate(doc, original, benchmark):
    must = review.require
    must(doc['version'] == 28 and doc['passed'] is True and doc['mode'] == 'simulation'
         and doc['api_calls'] == 0 and doc['verified_simulations'] == 2
         and doc['pair_verified'] is True, '不是通过核验的两轮仿真')
    must(doc['intent'] == original['intent'] == {'kind': 'position', 'value': 'middle'}
         and doc['instruction'] == original['instruction'], '与已保存的方位意图不符')
    must(doc['history_batch'] == benchmark['batch'] and doc['history_count'] == len(benchmark['rows']) == 9,
         '历史对照批次有变化')
    first, second = doc['pair']
    must(first['run'] != second['run'] and first['source_sha256'] != second['source_sha256'],
         '两轮来源重复')
    for scene, row in enumerate((first, second), start=1):
        ref = next(x for x in benchmark['rows'] if x['scene'] == scene and x['selector'] == 'middle')
        order = [next(x['color'] for x in benchmark['rows'] if x['scene'] == scene
                      and x['selector'] == k) for k in ('left','middle','right')]
        must(row['scene'] == scene and row['selector'] == 'middle' and row['text'] == doc['instruction']
             and row['order'] == order and order[1] == row['color'] == ref['color']
             and row['decision'] == ref['decision'], '场景、选择或区域判断不符')
        must(re.fullmatch('[a-f0-9]{64}', row['source_sha256']) and row['camera_requests'] > 0,
             '缺少原始批次标识或取图计数')
    err = first['error']
    must(first['decision'] == 'allow' and first['commands'] == PLAN and math.isfinite(err)
         and 0 <= err <= 15 and err == doc['placement_error_mm']
         and doc['within_5mm'] == (err <= 5), '放置误差或动作顺序不符')
    must(second['decision'] == 'outside' and second['error'] is None
         and second['commands'] == ['observe'] and doc['blocked_only_observed'] is True,
         '越界记录包含额外动作或落点')
    return first, second


def check():
    root = review.ROOT
    doc = review.load(root/'evidence/demo_summary.json')
    data = review.load(root/'evidence/project_summary.json')
    first, second = validate(doc, data['live'], data['history'])
    if 'reports/demo.html' in review.load(root/'manifest.json')['files']:
        review.require(review.sha(root/'reports/demo.html') == doc['report_sha256'], '演示页与汇总不一致')
    print('PAIR OK | 两轮已保存的仿真记录 |', doc['instruction'])
    print('场景 1 | 绿色 | 已放置 %.3f mm' % first['error'])
    print('场景 2 | 红色 | 区外，动作记录', ' → '.join(second['commands']))
