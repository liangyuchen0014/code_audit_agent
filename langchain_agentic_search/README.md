# LangChain Agentic Search 说明

这个目录实现了基于 LangChain 的 Agentic search 流程，用于让大模型围绕单条需求在目标代码仓库中自主搜索文件、查看代码、汇总结论，并输出结构化结果、日志、token 统计和持久化产物。

## 运行方式

```
.venv\Scripts\python.exe ..\requirement_consistency_checker_agentic.py --target-root D:/your/codebase/root
```

## 目录结构与代码作用

```text
.
├── README.md              # 本说明文件
├── __init__.py            # 对外导出公共入口与类型
├── artifacts.py           # 运行产物对象，保存结果、token、transcript、metadata 等
├── config.py              # LangChain / ChatOpenAI 模型初始化
├── filesystem.py          # 受限文件系统访问层，负责目录遍历、glob、grep、读文件
├── persistence.py         # 将运行结果保存为 CSV 和 Markdown
├── pipeline.py            # 主执行管线：构建 agent、调用模型、聚合 token、提取 transcript
├── prompting.py           # system prompt 和 user prompt 构造
├── runtime_logging.py     # 运行时摘要日志输出
├── schemas.py             # 结构化输出 schema（AgenticSearchAssessment）
└── tools.py               # 将文件系统能力封装成 LangChain tools
```

各文件职责可以概括为：

- `config.py`
  负责把项目配置里的模型参数转成 `ChatOpenAI` 实例。

- `filesystem.py`
  负责底层代码仓访问控制。这里定义哪些目录会被忽略、哪些文件扩展名允许被 agent 读取，以及如何把所有路径限制在 `target_root` 以内。

- `tools.py`
  负责把 `CodebaseExplorer` 暴露为 LangChain agent 可调用的工具。

- `prompting.py`
  负责告诉 agent 应该如何搜索、如何判断实现状态、以及如何用中文输出结果。

- `schemas.py`
  定义 agent 最终必须交付的结构化结果字段，例如 `status`、`confidence`、`evidence`、`source_files`、`detail`。

- `pipeline.py`
  这是主流程入口。它会：
  1. 创建模型和工具
  2. 调用 `create_agent(...)`
  3. 捕获 transcript
  4. 聚合 token usage
  5. 生成 `AgenticSearchRun`

- `runtime_logging.py`
  负责把 agent 执行期间的重要事件以摘要日志形式打印出来，例如模型调用开始/结束、工具调用开始/结束、每轮 token 使用情况等。

- `persistence.py`
  负责把本次运行的结果写入：
  - `output/result.csv`
  - `output/result_md/{timestamp}_{req_id}.md`

- `artifacts.py`
  定义运行结果对象 `AgenticSearchRun`，把最终业务结论和运行元数据统一封装。

## 工具介绍

### `list_dir`

功能：
- 列出某个仓库相对路径下可见的目录和源码文件。

适合场景：
- agent 需要先理解代码目录结构时使用
- 在不知道具体文件名时，先看某个目录下都有哪些模块

特点：
- 只展示允许访问的目录和源码文件
- 会自动忽略 `.aider.tags.cache*`、`.git`、`__pycache__` 等目录
- 不允许越出 `target_root`

### `glob_search`

功能：
- 按 glob 模式查找仓库中的文件或目录，例如 `src/**/*.c`

适合场景：
- agent 已经大致知道想找哪类文件，但还不知道具体路径
- 想按目录、扩展名或命名模式做快速筛选

特点：
- 支持类似 `**/*`、`src/**/*.h` 这样的模式
- 返回的是仓库相对路径
- 仍然受允许扩展名和忽略目录规则约束

### `grep_code`

功能：
- 对源码内容做正则搜索，返回命中的文件、行号和代码片段

适合场景：
- 根据需求关键词、函数名、宏名、结构体名快速定位实现位置
- 先做粗召回，再决定读哪些文件

特点：
- 支持正则表达式
- 支持通过 `include_glob` 限定搜索范围
- 支持大小写敏感/不敏感搜索
- 返回结果带有 `path:line: snippet`

### `read_source_file`

功能：
- 读取指定源码文件的局部内容，并附带行号

适合场景：
- agent 已经通过 `glob_search` 或 `grep_code` 找到候选文件，需要进一步确认实现细节
- 需要查看函数实现、条件分支、变量赋值、注释说明等

特点：
- 输入是仓库相对路径
- 支持从指定起始行读取
- 支持限制最大读取行数
- 只允许访问受控源码文件，不能直接读任意路径

## 典型工作方式

一个典型的 agent 搜索过程通常是：

1. 先用 `list_dir` 了解目录结构
2. 再用 `glob_search` 缩小目标文件范围
3. 用 `grep_code` 搜关键词、函数名、宏名或需求中的核心术语
4. 最后用 `read_source_file` 读取候选文件确认是否真正实现了需求

这四个工具组合起来，构成了一个“先粗搜、再细读、最后归纳”的 Agentic search 工作流。

## `create_agent(...)` 与 `agent.invoke(...)` 的执行方式

在这套实现里，先通过 `create_agent(...)` 创建 agent：

```python
agent = create_agent(
    model=model,
    tools=tools,
    system_prompt=build_system_prompt(llm_settings.system_prompt),
    response_format=ToolStrategy(
        schema=AgenticSearchAssessment,
        tool_message_content="Structured requirement consistency assessment captured.",
        handle_errors="Return exactly one valid structured assessment with all required fields.",
    ),
)
```

然后再通过 `agent.invoke(...)` 真正执行一次需求分析任务。

执行 `agent.invoke(...)` 时，agent 并不是只调用一次模型然后直接返回，而是会进入一个典型的 agent loop：

1. 把当前 `messages` 发送给模型
2. 模型判断是否需要调用工具
3. 如果需要，就执行对应工具
4. 将工具输出追加回上下文
5. 再次调用模型继续推理
6. 重复以上过程，直到模型认为已经拿到足够证据，可以输出最终结论

对于本项目来说，这个循环通常会表现为：

1. 读取需求内容
2. 用 `list_dir` 或 `glob_search` 了解代码结构
3. 用 `grep_code` 搜索关键词、函数名、宏名、模块名
4. 用 `read_source_file` 读取候选文件内容
5. 根据读到的代码继续决定要不要追加搜索
6. 最终输出结构化结果 `AgenticSearchAssessment`

### 它是不是 ReAct？

从行为上看，可以认为“是”。

因为它确实会自动完成：

- 思考下一步该做什么
- 决定调用哪个工具
- 读取工具返回结果
- 基于结果继续思考
- 最后给出结论

这和常说的 “Reason + Act” 模式非常接近。

但更准确地说，这里使用的是 LangChain `create_agent(...)` 提供的通用 agent loop。它的行为通常很像 ReAct，但不一定严格按论文中显式输出 `Thought / Action / Observation` 这种文本格式运行。也就是说：

- 方法论上，它属于 ReAct 风格的 agent 执行
- 工程实现上，它是 LangChain 的工具调用循环

### 为什么这对本项目重要？

因为本项目要做的不是“一次性把所有代码塞进 prompt”，而是让模型围绕单条需求逐步搜索和确认代码证据。

所以 `agent.invoke(...)` 的价值就在于：

- 它允许模型分步搜索，而不是一次性盲猜
- 它可以根据工具输出动态调整下一步动作
- 它能把最终结论建立在真实代码证据之上
- 它天然适合和 transcript、token 统计、运行日志结合

从工程角度看，这正是 Agentic search 相比 baseline prompt stuffing 的关键区别。
