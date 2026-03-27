# 代码走查智能体

基于 FastAPI 的代码走查平台，包含静态报告导入、经验库、需求一致性校验和 Agentic Search 能力。

## 运行入口

- Windows 一键入口：`setup.bat`
- 通用脚本入口：`python scripts/manage.py`
- Web 服务入口：`server.py`
- 前端静态资源：`web/`

## 快速开始

### Windows

安装依赖：

```bat
setup.bat install
```

安装依赖并启动服务：

```bat
setup.bat start
```
在终端展示log：
```bat
scripts\start.bat fg
```

### 通用方式

安装依赖：

```bash
python scripts/manage.py setup install
```

后台启动服务：

```bash
python scripts/manage.py start
```

前台启动服务：

```bash
python scripts/manage.py start fg
```

启动成功后访问：

```text
http://127.0.0.1:8000
```

## MySQL 说明

平台启动时会在 `server.py` 的 startup 阶段初始化经验库表，数据库配置来自 `config.py` 中的 `MYSQL_SETTINGS`。

默认配置：

- Host: `127.0.0.1`
- Port: `3366`
- Database: `smartinsight`

当前脚本行为：

- `setup install` 只安装依赖，并检查 MySQL 是否可达，不会强制启动 MySQL。
- `setup start` / `start` 会先检查 MySQL。
- 在 Windows 且 MySQL 位于本机时，脚本会尝试自动启动 MySQL 服务。
- 可通过环境变量 `MYSQL_SERVICE_NAME` 指定服务名，例如 `MySQL80`。

如果 MySQL 不可达，服务启动会直接失败并给出提示。

## 常用命令

查看服务状态：

```bash
python scripts/manage.py status
```

停止服务：

```bash
python scripts/manage.py stop
```

Windows 也可以直接用：

```bat
scripts\start.bat status
scripts\stop.bat
```

## 打包

生成可执行程序：

```bat
setup.bat build
```

或：

```bash
python scripts/manage.py build
```

该命令调用 `build.py`，使用 PyInstaller 生成 Windows 可执行包。

如果只想导出一份运行时文件目录到 `dist/`：

```bash
python scripts/manage.py package
```

## 运行日志

- 后台启动时，服务日志写入 `generated/logs/server.log`
- 前台启动时，日志直接输出在当前终端
- “经验智能校验”现在是手动触发，并会把逐文件校验进度流式显示到页面右侧日志区

## 目录说明

- `server.py`: FastAPI 服务入口
- `web/`: HTML、CSS、JS、图标等前端资源
- `services/`: 业务服务逻辑
- `langchain_agentic_search/`: Agentic Search 相关实现
- `scripts/manage.py`: 当前统一的脚本入口
