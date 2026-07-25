# Windows 系统性能检测与优化工具（system_optimizer）

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![psutil](https://img.shields.io/badge/psutil-7.2.2-blue)
![Tests](https://img.shields.io/badge/tests-passing-brightgreen)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)

一个「安全克制」的 Windows 性能检测与优化脚本：系统层**只读检测 + 安全清理**，浏览器层**完全只读**。
所有写操作（删文件、改配置、注册计划任务）执行前均单独确认，并写入审计日志，可追溯、不触碰隐私。

## 使用流程

```mermaid
flowchart TD
    A[开始: Python 3.13 + psutil] --> B{选择命令}
    B -->|"只读巡检 生成报告"| C["--scan"]
    B -->|"预览删除 不实际删"| D["--clean --dry-run"]
    B -->|"实时监控"| E["--monitor"]
    B -->|"自动只读巡检"| F["--daemon 注册计划任务"]
    C --> G[生成进程 / 资源报告]
    D --> H[预览将删内容, 不确认不删不写审计]
    E --> I[实时 CPU / 内存 / 磁盘]
    F --> J[每日 09:00 只读巡检]
```

## 环境要求

- Windows 系统（脚本启动即检查 `os.name == "nt"`）
- Python 3.10+（推荐 3.13）
- 依赖 `psutil`：首次运行若缺失会自动尝试 `pip install psutil`

## 安装

```bash
pip install psutil
```

直接运行启动器即可，无需额外打包：

```bash
python system_optimizer.py
```

## 快速开始

```bash
python system_optimizer.py                 # 进入交互菜单
python system_optimizer.py --scan          # 扫描进程 + 生成报告 + 写巡检日志
python system_optimizer.py --clean         # 清理临时文件（逐项确认）
python system_optimizer.py --clean --dry-run   # 仅预览将要删除的内容，不删任何文件
python system_optimizer.py --monitor       # 实时监控 CPU/内存/磁盘
python system_optimizer.py --daemon        # 注册每日 09:00 自动只读巡检（计划任务）
```

## 命令行参数

| 参数 | 说明 |
|---|---|
| `--scan` | 扫描进程并生成报告，写入 `logs/scan_YYYYMMDD.jsonl`；超阈值弹 Toast |
| `--monitor` | 系统资源实时监控（`Ctrl+C` 退出） |
| `--startup` | 检测开机启动项与建议 |
| `--clean` | 清理临时文件与缓存（逐项确认，仅删文件保留目录） |
| `--clean --dry-run` | **预演模式**：只读遍历统计文件数/总大小/样例路径并输出预览，不确认、不删除、不写审计 |
| `--browser-check` | Edge 浏览器私有数据「肥胖度」检查（只读） |
| `--schedule <间隔>` | 进程常驻巡检，如 `30m` / `2h` / `1d` |
| `--daemon` | 注册 Windows 任务计划（每日 09:00 只读巡检） |
| `--daemon --remove` | 卸载上述任务计划 |
| `--all` | 扫描 + 监控 + 启动项 + 浏览器检查 + 清理（清理仍逐项确认） |
| `--silent` | 静默模式：告警写入日志、不弹窗（用于后台/守护） |
| `--threshold <MB>` | 临时文件占用告警阈值（默认 `1024`，来自配置） |
| `--disk-threshold <%>` | 磁盘使用率告警阈值（默认 `90`，来自配置） |
| `--dry-run` | 配合 `--clean` / `--all` 的清理步骤进入预演 |
| `-h`, `--help` | 显示完整用法与全部可用命令选项并退出；任何系统、非交互环境也可用 |

## 非交互环境（无终端）行为

脚本是交互式工具，正常情况下在终端中运行。当它被 **CI / 管道 / 计划任务** 等没有标准输入
（`stdin`）的环境调用时，原先会在读取用户输入的 `input()` / `confirm()` 处抛出 `EOFError`
而崩溃。现已做优雅降级处理：

- `-h` / `--help` 优先于平台检查处理，可在**任何环境**（含非 Windows、无终端）打印用法后干净退出。
- 预演 / 扫描等**不依赖用户输入**的路径（如 `--clean --dry-run`、`--scan --silent`）在无 `stdin`
  时照常完成、不抛异常。
- 任何需要确认的环节（`confirm()`）遇到 EOF 时按**安全语义返回「否」**（默认不执行删除）；
  交互菜单遇到 EOF 时自动退出（等同选择 `0`）。

> 因此在自动化场景可直接使用 `--scan --silent`、`--clean --dry-run` 等命令，无需终端也不会误删文件。

## 配置外置（config.json）

阈值等配置从项目根目录的 `config.json` 读取；文件缺失或格式错误时安全回退默认值，不中断运行。
`--threshold` / `--disk-threshold` 可临时覆盖配置；**CLI 参数优先于配置文件**。

当前 `config.json` 内容（默认）：

```json
{
  "temp_threshold_mb": 1024.0,
  "disk_alert_percent": 90.0
}
```

| 字段 | 含义 | 默认值 | 说明 |
|---|---|---|---|
| `temp_threshold_mb` | 临时文件占用告警阈值（MB） | `1024.0` | 超过即提示清理；可用 `--threshold` 覆盖 |
| `disk_alert_percent` | 磁盘使用率告警阈值（%） | `90.0` | 单盘使用率超过即告警；可用 `--disk-threshold` 覆盖，适配大容量磁盘 |

> 改完 `config.json` 无需重新注册计划任务即可生效。

## 守护巡检与 config.json

`--daemon` 注册的计划任务命令为 `python system_optimizer.py --scan --silent`，并通过
`schtasks /create /c <项目目录>` 将工作目录设为项目根，因此每次自动巡检都会**实时读取**
`config.json`，外置阈值对守护场景同样生效。

## 输出与日志

- `logs/scan_YYYYMMDD.jsonl`：每次巡检的结构化记录（`scan_time` / `user` / `disks` / `temp_total_mb` / `alerts` / `toast_backend` 等）
- `logs/maintenance.jsonl`：所有写/删/注册动作的可追溯审计（含 Toast 后端 `backend_used` / `backend_tried`）

## 安全红线

- 只读优先：检测、浏览器检查绝不修改任何数据。
- 写操作须经确认与审计：删除文件、注册/卸载计划任务均逐项确认并写入 `maintenance.jsonl`。
- 隐私零触碰：浏览器检查只读「肥胖度」统计，不读取 Cookies / 历史等隐私内容。
- 阈值等参数均来自代码与配置，不臆造命令行参数。

## 测试

```bash
pytest          # 隔离 venv（Python 3.13 + psutil 7.2.2）下全量通过
```

覆盖：临时文件大小统计与符号链接跳过、清理预演不删文件、磁盘阈值生效、参数解析、配置读取与回退、Toast 后端审计、计划任务工作目录注入，以及 `--help` 参数调用与非 TTY 环境下的优雅退出测试用例等。
