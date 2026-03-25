import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if __package__:
    from .repomap import RepoMap, Tag
else:
    from repomap.repomap import RepoMap, Tag


class SimpleModel:
    def token_count(self, text):
        # Keep token estimate fast and deterministic.
        return max(1, len(text) // 4)


class RepoMapIO:
    def __init__(self, verbose=False):
        self.verbose = verbose

    def read_text(self, fname):
        try:
            return Path(fname).read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return ""

    def tool_output(self, msg):
        if self.verbose:
            print(msg)

    def tool_warning(self, msg):
        if self.verbose:
            print(f"WARNING: {msg}")

    def tool_error(self, msg):
        print(f"ERROR: {msg}")


def collect_source_files(source_dir, extensions):
    files = []
    for path in source_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in extensions:
            files.append(path.resolve())
    files.sort()
    return files


def resolve_user_path(path_str, root, source_dir):
    p = Path(path_str)
    if p.is_absolute():
        return p.resolve()

    # Try root-relative first, then source-relative.
    root_rel = (root / p).resolve()
    if root_rel.exists():
        return root_rel

    return (source_dir / p).resolve()


def to_ascii_safe(text):
    return text.encode("ascii", "backslashreplace").decode("ascii")


def extract_file_heads(repo_map_text):
    heads = []
    for line in repo_map_text.splitlines():
        striped = line.strip()
        if striped.endswith(":") and ("/" in striped or "\\" in striped):
            heads.append(striped[:-1])
    return heads


def write_txt(output_path, repo_map_text):
    output_path.write_text(repo_map_text, encoding="utf-8")


def write_md(output_path, stats, repo_map_text):
    lines = [
        "# RepoMap Export",
        "",
        "## Stats",
        f"- target_root: {stats['target_root']}",
        f"- source_dir: {stats['source_dir']}",
        f"- files_total: {stats['files_total']}",
        f"- chat_files: {stats['chat_files']}",
        f"- other_files: {stats['other_files']}",
        f"- elapsed_sec: {stats['elapsed_sec']}",
        f"- map_chars: {stats['map_chars']}",
        f"- map_lines: {stats['map_lines']}",
        f"- map_tokens_est: {stats['map_tokens_est']}",
        "",
        "## RepoMap",
        "",
        "```text",
        repo_map_text,
        "```",
        "",
    ]
    output_path.write_text("\n".join(lines), encoding="utf-8")


def build_mermaid_graph(ranked_tags, edge_limit=300):
    lines = ["graph TD"]
    edges = set()
    file_nodes = set()
    symbol_nodes = set()

    edge_count = 0
    for item in ranked_tags:
        if not isinstance(item, Tag):
            continue
        if item.kind != "def":
            continue

        file_id = f"F_{abs(hash(item.rel_fname))}"
        symbol_id = f"S_{abs(hash((item.rel_fname, item.name)))}"

        file_label = item.rel_fname.replace('"', "'")
        symbol_label = item.name.replace('"', "'")

        if file_id not in file_nodes:
            lines.append(f'{file_id}["{file_label}"]')
            file_nodes.add(file_id)

        if symbol_id not in symbol_nodes:
            lines.append(f'{symbol_id}["{symbol_label}"]')
            symbol_nodes.add(symbol_id)

        edge = (file_id, symbol_id)
        if edge in edges:
            continue

        lines.append(f"{file_id} --> {symbol_id}")
        edges.add(edge)
        edge_count += 1

        if edge_count >= edge_limit:
            break

    return "\n".join(lines) + "\n", len(file_nodes), len(symbol_nodes), len(edges)


def write_graph(output_path, ranked_tags):
    content, file_count, symbol_count, edge_count = build_mermaid_graph(ranked_tags)
    output_path.write_text(content, encoding="utf-8")
    return file_count, symbol_count, edge_count


def infer_target_label(target_root):
    candidate = target_root.name
    generic_names = {"code", "src", "source", "sources", "repo", "project"}
    if candidate.lower() in generic_names and target_root.parent != target_root:
        candidate = target_root.parent.name

    safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in candidate)
    safe = safe.strip("_")
    return safe or "repo"


def resolve_output_path(output_arg, target_root, suffix):
    default_name = f"repomap_{infer_target_label(target_root)}{suffix}"

    if not output_arg:
        output_dir = Path.cwd() / "output"
        output_dir.mkdir(parents=True, exist_ok=True)
        return (output_dir / default_name).resolve()

    raw_output = str(output_arg)
    output_path = Path(output_arg)

    looks_like_dir = (
        raw_output.endswith(("/", "\\"))
        or output_path.exists() and output_path.is_dir()
        or output_path.suffix == ""
    )

    if looks_like_dir:
        if output_path.exists() and output_path.is_file():
            fallback_path = output_path.with_name(f"{output_path.name}_legacy.txt")
            output_path.rename(fallback_path)
        output_path.mkdir(parents=True, exist_ok=True)
        return (output_path / default_name).resolve()

    output_path.parent.mkdir(parents=True, exist_ok=True)
    return output_path.resolve()


def parse_args():
    parser = argparse.ArgumentParser(
        description="Run aider RepoMap over a target repository and export the output.",
    )
    parser.add_argument(
        "--target-root",
        required=True,
        help="Target repository root (for example: D:/All_Programs/embed_code_demo/code)",
    )
    parser.add_argument(
        "--source-dir",
        default="src",
        help="Source directory under target root, or absolute path",
    )
    parser.add_argument(
        "--chat-file",
        action="append",
        default=[],
        help="Chat file path (can be repeated). Relative paths are resolved under target root.",
    )
    parser.add_argument(
        "--mentioned-fname",
        action="append",
        default=[],
        help="Mentioned relative filename (can be repeated)",
    )
    parser.add_argument(
        "--mentioned-ident",
        action="append",
        default=[],
        help="Mentioned identifier (can be repeated)",
    )
    parser.add_argument(
        "--map-tokens",
        type=int,
        default=1500,
        help="RepoMap token budget",
    )
    parser.add_argument(
        "--max-context-window",
        type=int,
        default=128000,
        help="Max context window used by RepoMap",
    )
    parser.add_argument(
        "--map-mul-no-files",
        type=int,
        default=4,
        help="Map multiplier when chat_files is empty",
    )
    parser.add_argument(
        "--refresh",
        choices=["auto", "always", "files", "manual"],
        default="auto",
        help="RepoMap refresh strategy",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Force bypassing map cache in current run",
    )
    parser.add_argument(
        "--extensions",
        default=".c,.h,.s,.cpp,.hpp",
        help="Comma-separated source file extensions",
    )
    parser.add_argument(
        "--format",
        choices=["txt", "md", "graph"],
        default="txt",
        help="Output format: txt, markdown, or mermaid graph",
    )
    parser.add_argument(
        "--output",
        default="./output/",
        help="Output file path or directory; default is ./output/repomap_export.<ext>",
    )
    parser.add_argument(
        "--preview-lines",
        type=int,
        default=20,
        help="How many RepoMap lines to print to stdout as preview",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose RepoMap logging",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    target_root = Path(args.target_root).resolve()
    if not target_root.exists() or not target_root.is_dir():
        raise SystemExit(f"target root not found or not a directory: {target_root}")

    source_dir = Path(args.source_dir)
    if not source_dir.is_absolute():
        source_dir = (target_root / source_dir).resolve()

    if not source_dir.exists() or not source_dir.is_dir():
        raise SystemExit(f"source dir not found or not a directory: {source_dir}")

    extensions = {
        ext.strip().lower() for ext in args.extensions.split(",") if ext.strip()
    }
    source_files = collect_source_files(source_dir, extensions)
    if not source_files:
        raise SystemExit("no source files found for selected extensions")

    chat_files = []
    for user_path in args.chat_file:
        resolved = resolve_user_path(user_path, target_root, source_dir)
        if resolved.exists() and resolved.is_file():
            chat_files.append(resolved)

    chat_files = sorted(set(chat_files))
    chat_set = set(chat_files)
    other_files = [f for f in source_files if f not in chat_set]

    if not other_files:
        raise SystemExit(
            "other_files is empty; add more source files or reduce chat files"
        )

    mentioned_fnames = set(args.mentioned_fname)
    mentioned_idents = set(args.mentioned_ident)

    io_obj = RepoMapIO(verbose=args.verbose)
    rm = RepoMap(
        map_tokens=args.map_tokens,
        root=str(target_root),
        main_model=SimpleModel(),
        io=io_obj,
        verbose=args.verbose,
        max_context_window=args.max_context_window,
        map_mul_no_files=args.map_mul_no_files,
        refresh=args.refresh,
    )

    started = time.time()
    repo_map = rm.get_repo_map(
        chat_files=[str(p) for p in chat_files],
        other_files=[str(p) for p in other_files],
        mentioned_fnames=mentioned_fnames,
        mentioned_idents=mentioned_idents,
        force_refresh=args.force_refresh,
    )
    elapsed = round(time.time() - started, 3)

    if not repo_map:
        raise SystemExit("RepoMap returned empty output")

    map_lines = repo_map.splitlines()
    stats = {
        "target_root": str(target_root),
        "source_dir": str(source_dir),
        "files_total": len(source_files),
        "chat_files": len(chat_files),
        "other_files": len(other_files),
        "elapsed_sec": elapsed,
        "map_chars": len(repo_map),
        "map_lines": len(map_lines),
        "map_tokens_est": int(rm.token_count(repo_map)),
    }

    suffix = {"txt": ".txt", "md": ".md", "graph": ".mmd"}[args.format]
    output_path = resolve_output_path(args.output, target_root, suffix)

    graph_info = None
    if args.format == "txt":
        write_txt(output_path, repo_map)
    elif args.format == "md":
        write_md(output_path, stats, repo_map)
    else:
        ranked_tags = rm.get_ranked_tags(
            chat_fnames=[str(p) for p in chat_files],
            other_fnames=[str(p) for p in other_files],
            mentioned_fnames=mentioned_fnames,
            mentioned_idents=mentioned_idents,
            progress=None,
        )
        graph_info = write_graph(output_path, ranked_tags)

    heads = extract_file_heads(repo_map)

    print(f"REPOMAP_STATUS=ok")
    print(f"TARGET_ROOT={stats['target_root']}")
    print(f"SOURCE_DIR={stats['source_dir']}")
    print(f"OUTPUT_FORMAT={args.format}")
    print(f"OUTPUT_PATH={output_path}")
    print(f"FILES_TOTAL={stats['files_total']}")
    print(f"CHAT_FILES={stats['chat_files']}")
    print(f"OTHER_FILES={stats['other_files']}")
    print(f"ELAPSED_SEC={stats['elapsed_sec']}")
    print(f"MAP_CHARS={stats['map_chars']}")
    print(f"MAP_LINES={stats['map_lines']}")
    print(f"MAP_TOKENS_EST={stats['map_tokens_est']}")
    print(f"FILE_HEADS={len(heads)}")
    if not heads:
        print("WARNING=RepoMap contains no tagged file sections; output likely fell back to plain file listing")
        print("WARNING_HINT=This usually means tag extraction failed, often due tree-sitter parser download/config issues rather than missing CLI arguments")

    if graph_info:
        file_nodes, symbol_nodes, edges = graph_info
        print(f"GRAPH_FILE_NODES={file_nodes}")
        print(f"GRAPH_SYMBOL_NODES={symbol_nodes}")
        print(f"GRAPH_EDGES={edges}")

    print("TOP_FILE_HEADS_START")
    for head in heads[:10]:
        print(to_ascii_safe(head))
    print("TOP_FILE_HEADS_END")

    print("PREVIEW_START")
    for line in map_lines[: max(0, args.preview_lines)]:
        print(to_ascii_safe(line))
    print("PREVIEW_END")


if __name__ == "__main__":
    main()
