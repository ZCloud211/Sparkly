# Sparkly（火花）

火花是一个 Windows 11 桌面客户端，用来查看抖音好友的聊天火花，并手动或定时发送续火消息。界面采用 Fluent 风格，支持浅色、深色和跟随系统。

![火花 0.1 总览界面的实际截图](docs/images/overview.png)

截图使用本地示例数据。昵称、头像和火花天数均为虚构，实际使用时会从已登录的抖音聊天列表同步。

## 功能

- **火花总览**显示好友头像、火花天数和续火统计。支持单人续火，也可以批量处理开启了自动续火的好友。
- **续火策略**支持每日定时、发送间隔、重试次数和消息池。内容可以是文字，也可以是抖音原生表情，例如 `表情：续火花`。
- **执行日志**记录每次任务的好友、触发方式、发送内容和结果。
- **连接与设置**提供登录检测、好友同步、开机启动、托盘驻留和界面主题。

## 运行 0.2

需要 Windows 11 和 Microsoft Edge。下载 [Windows x64 便携版](https://github.com/ZCloud211/Sparkly/releases/download/v0.2/Sparkly-0.2-Windows-x64-portable.zip)，完整解压后运行 `Sparkly.exe`。便携版自带 Python 运行环境。

从源码运行需要 64 位 Python 3.11。下载或克隆本仓库后，在项目目录中打开 PowerShell。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements/windows.txt
.\.venv\Scripts\python.exe -m sparkly
```

1. 在「连接与设置」点击「测试连接」。如需登录或验证，按打开的 Edge 窗口提示操作。
2. 点击「同步好友」，或在「火花总览」按抖音昵称添加好友。
3. 点击「立即续火」，或点击好友行上的「续火」。使用定时功能时，在「续火策略」保存设置，并保持火花在前台或托盘运行。

火花需要双方当天都发过消息才会点亮。火花显示续火发送结果，实际点亮状态以抖音为准。

首次连接后，Sparkly 会在后台保留 Edge 的抖音会话。续火、好友同步和连接检测共用该会话，退出 Sparkly 时关闭后台浏览器。

## 项目结构

| 路径 | 内容 |
| --- | --- |
| `sparkly/ui/` | 主窗口、页面和图标 |
| `sparkly/douyin/` | 网页会话、好友同步、续火任务和消息发送 |
| `sparkly/storage/` | 数据路径、设置和执行日志 |
| `sparkly/windows/` | Windows 原生标题栏和自启动 |
| `requirements/` | Windows 运行依赖 |
| `tests/` | 使用临时配置和模拟数据的回归测试 |
| `docs/` | 运行说明和界面截图 |

安装依赖后，可以在项目目录运行 `python -m tests.test_client`。

## 本地数据与许可

设置、日志、头像缓存和浏览器登录资料保存在本机的 `%LOCALAPPDATA%\SparkButton`。

发送核心基于 [unmev/douyin-auto-fire](https://github.com/unmev/douyin-auto-fire)，保留其 [PolyForm Noncommercial 许可声明](LICENSE)。Lucide 图标的许可见 [LICENSE-LUCIDE](LICENSE-LUCIDE)，界面依赖的许可请见 [PySide6-Fluent-Widgets](https://pypi.org/project/PySide6-Fluent-Widgets/)。
