# RepoMap 导出说明

这个目录包含一套从 `aider` 中剥离出来的本地 `RepoMap` 实现，以及一个用于对外部代码仓生成 repo map 的命令行脚本。

主入口文件是 [repomap_export.py](./repomap_export.py)。

## 在当前仓库中运行

请在仓库根目录执行命令：

```powershell
python repomap/repomap_export.py `
  --target-root D:/All_Programs/embed_code_demo/code `
  --source-dir src `
  --force-refresh
```

也可以用模块方式运行：

```powershell
python -m repomap.repomap_export `
  --target-root D:/All_Programs/embed_code_demo/code `
  --source-dir src `
  --force-refresh
```

## 推荐环境

建议使用独立环境，不要直接在 `base` 环境中运行。

`conda` 示例：

```powershell
conda create -n repomap-demo python=3.11 -y
conda activate repomap-demo
python -m pip install -r requirements.txt
```

这套剥离版 RepoMap 已验证可工作的关键解析依赖组合如下：

- `grep-ast==0.9.0`
- `tree-sitter-language-pack==0.13.0`

较新的 `tree-sitter-language-pack` 版本可能会改变运行时下载行为，导致 parser 下载失败后退化成只有文件列表的输出。

## 快速示例

导出纯文本：

```powershell
python repomap/repomap_export.py `
  --target-root D:/All_Programs/embed_code_demo/code `
  --source-dir src `
  --format txt `
  --output ./output/
```

导出 Markdown：

```powershell
python repomap/repomap_export.py `
  --target-root D:/All_Programs/embed_code_demo/code `
  --source-dir src `
  --format md `
  --output ./output/
```

导出 Mermaid 图：

```powershell
python repomap/repomap_export.py `
  --target-root D:/All_Programs/embed_code_demo/code `
  --source-dir src `
  --format graph `
  --output ./output/
```

带相关性提示的示例：

```powershell
python repomap/repomap_export.py `
  --target-root D:/All_Programs/embed_code_demo/code `
  --source-dir src `
  --chat-file src/bsp/usrConfig.c `
  --mentioned-fname kernel/core/tsk `
  --mentioned-fname kernel/core/int `
  --mentioned-ident szos_tsk `
  --mentioned-ident szos_tsk_create `
  --mentioned-ident INT_RESTRICT `
  --mentioned-ident bcopy `
  --mentioned-ident yc `
  --map-tokens 1500 `
  --format md `
  --output ./output/ `
  --preview-lines 20 `
  --force-refresh
```

如果 `--output` 传的是目录，脚本会自动生成类似下面的文件名：

- `output/repomap_embed_code_demo.txt`
- `output/repomap_embed_code_demo.md`
- `output/repomap_embed_code_demo.mmd`

## 重要参数

- `--target-root`：目标仓库根目录。
- `--source-dir`：目标仓库中的源码目录，也可以传绝对路径。
- `--chat-file`：当前已经关注的文件，这些文件会从 `other_files` 中排除。
- `--mentioned-fname`：用于排序加权的文件名提示。
- `--mentioned-ident`：用于排序加权的标识符提示。
- `--map-tokens`：repo map 的 token 预算。
- `--refresh`：缓存刷新策略，支持 `auto|always|files|manual`。
- `--force-refresh`：本次运行跳过 map cache，强制重新生成。
- `--format`：输出格式，支持 `txt|md|graph`。
- `--output`：输出文件路径或输出目录。
- `--preview-lines`：标准输出中打印的预览行数。

## 输出说明

CLI 会输出一组结构化状态行，例如：

- `REPOMAP_STATUS=ok`
- `FILES_TOTAL=...`
- `MAP_TOKENS_EST=...`
- `PREVIEW_START ... PREVIEW_END`

这样更方便拿去做脚本封装或实验记录。

## 缓存说明

RepoMap 会把 tag cache 写到目标仓库根目录下，例如：

- `.aider.tags.cache.v3`
- `.aider.tags.cache.v4`

如果你之前使用过原始 `aider` 包，旧缓存里可能还保存着引用 `aider` 模块路径的 pickle 数据。遇到缓存相关错误时，删除这些缓存目录并重新运行 `--force-refresh` 即可。

示例：

```powershell
Remove-Item -Recurse -Force D:/All_Programs/embed_code_demo/code/.aider.tags.cache.v4 -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force D:/All_Programs/embed_code_demo/code/.aider.tags.cache.v3 -ErrorAction SilentlyContinue
```

## tree-sitter 说明

这套剥离版 RepoMap 依赖 `grep-ast`，而 `grep-ast` 会继续依赖 tree-sitter parser。

如果你看到大量类似下面的日志：

```text
Skipping file ... Download error: Failed to fetch manifest ...
```

通常说明 parser 包在运行时尝试下载元数据或解析器资源，但下载失败了。此时可能出现以下情况：

- RepoMap 仍然能运行结束。
- 但输出质量会下降，因为部分文件被跳过。
- 典型现象是结果退化成 plain file listing，只剩文件名，没有函数或符号。

对于当前这套剥离版，优先使用：

- `tree-sitter-language-pack==0.13.0`

此外，`repomap/queries/` 目录中的查询文件也是必需资源；如果这个目录缺失，即使脚本能运行，也可能无法正确抽取函数和符号。

## 其他说明

- 如果把所有收集到的文件都作为 `--chat-file` 传入，那么 `other_files` 会变空，RepoMap 就没有可排序对象了。
- Windows 终端如果编码支持有限，预览输出里的线框字符可能显示得不太正常。
- 当前仓库已经不再依赖 `aider.repomap`，请直接使用本仓库中的本地 `repomap` 包。
