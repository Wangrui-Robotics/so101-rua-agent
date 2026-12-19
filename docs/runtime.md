# 环境与运行范围

## 离线复核

Python 3.11+ 自带 tomllib。check、case 和内置单元测试都不需要 RUA、图形环境、网络或密钥。清单使用文件原始字节，跨平台复制请保留原有换行符。

## 可选的完整工作区命令

以下命令需要原来的 WSL 工作区以及 Day 23 至 26 的相同版本脚本。默认在本目录的上一级和 ~/SO101_RUA 查找，也可设置 SO101_WORKSPACE。程序验证脚本哈希后调用原工作区入口，输出仍保存在对应的 dayNN-output 目录中。

| 命令 | 行为 |
|---|---|
| `python3 main.py full-check` | 读取原始批次，核对动作、相机日志与图像哈希 |
| `python3 main.py audit` | 离线审计最近一批完整的九轮结果 |
| `python3 main.py demo --scene 1 --position middle` | 复用历史意图，启动一轮本地仿真 |
| `python3 main.py matrix` | 启动九轮本地仿真，使用已保存的意图 |
| `python3 main.py live` | 输入一条新指令，向北京百炼 Qwen3.8-Flash 提交一次文本请求，可能收费；通过检查后运行仿真 |

仅 live 需要密钥。密钥只在本地隐藏提示处输入，禁止写入代码库。仿真需要可用的本地端口 8792、OSMesa 与模型缓存。缓存缺失时原脚本可能尝试下载模型。没有真机控制模式。

## 外部依赖

原实验使用 [Hebbian-Robotics/rua](https://github.com/Hebbian-Robotics/rua) 的 examples/mujoco_sim 和 examples/python/hello_robot.py。实验记录的 RUA 修订为 4ca792086458731f7ed94d0b852c01e07e709439。SO-101 模型修订为 cebc667f5c8df182d08f248ce0760b8e4e2e71a0。版本来源是实验配置，未核定当前 Git 工作树有无本地改动。

保留 rua-4ca79208 中的 .venv、机器人模型、示例和三个 Rust 可执行文件 rua、hebbian-rua-server、hebbian-rua-media。requirements-sim.txt 仅列出仿真使用的三个核心 Python 包，完整运行环境仍需按上游项目配置。运行环境、原始日志、密钥与模型缓存均未打包。完整复核还需要 Day 14B、22、23、24、25 的原始输出。对外发布前请复核代码来源、许可和数据内容。
