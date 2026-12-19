#!/usr/bin/env python3
"""Portable offline review and optional WSL simulation adapter."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'src'))
import review


def workspace():
    configured = os.environ.get('SO101_WORKSPACE')
    candidates = [Path(configured).expanduser()] if configured else [ROOT.parent, Path.home()/'SO101_RUA']
    for p in candidates:
        if (p / 'day26_so101.py').is_file():
            for n in (23, 24, 25, 26):
                name = f'day{n}_so101.py'
                review.require((p/name).is_file() and review.sha(p/name) == review.sha(review.ENGINE/name),
                               '原工作区脚本缺失或版本不符 ' + name)
            return p.resolve()
    raise ValueError('需要原 WSL 工作区。可设置 SO101_WORKSPACE 指向 SO101_RUA。离线 check 和 case 无此依赖。')


def main():
    parser = argparse.ArgumentParser(description='SO-101 中文指令仿真与离线复核')
    commands = parser.add_subparsers(dest='cmd')
    commands.add_parser('check', help='离线核对打包证据，并重测相机逻辑')
    commands.add_parser('pair', help='复核两个已保存的中间方块场景')
    for cmd, help_text in [('case','离线查看一轮历史结果'),('demo','运行一轮本地仿真，复用已存意图'),
                           ('live','仅一条新指令，向千问发送文本，可能计费')]:
        p = commands.add_parser(cmd, help=help_text)
        p.add_argument('--scene', type=int, choices=(1,2,3), default=1)
        if cmd != 'live':
            p.add_argument('--position', choices=('left','middle','right'), default='middle')
    commands.add_parser('matrix', help='运行九轮本地仿真')
    commands.add_parser('audit', help='在原工作区复查最近的完整九轮实验')
    commands.add_parser('full-check', help='回到原工作区核对原始日志与图像')
    args = parser.parse_args()
    if args.cmd != 'live':
        os.environ.pop('DASHSCOPE_API_KEY', None)
    if args.cmd == 'pair':
        import pair
        review.verify()
        pair.check()
        return 0
    if args.cmd in (None, 'check', 'case'):
        data, tasks = review.check()
        if args.cmd == 'case':
            row = review.select(data, args.scene, args.position)
            print('历史记录 | 场景', args.scene, '|', tasks[args.position][0])
            print('选中',row['color'],'|',row['decision'],'|',' → '.join(row['commands']))
            if row['placement_error_mm'] is not None:
                print('放置误差 %.3f mm' % row['placement_error_mm'])
            print('报告位置 reports/project.html#trial%d' % row['trial'])
        return 0
    review.verify()
    base = workspace()
    sub = ['check' if args.cmd == 'full-check' else args.cmd]
    if args.cmd in ('demo','live'):
        sub += ['--scene', str(args.scene)]
    if args.cmd == 'demo':
        sub += ['--position', args.position]
    print('使用原工作区', base, '|', ' '.join(sub), flush=True)
    return subprocess.run([sys.executable, '-B', base/'day26_so101.py', *sub], cwd=base).returncode


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('STOP |', error, file=sys.stderr)
        sys.exit(1)
