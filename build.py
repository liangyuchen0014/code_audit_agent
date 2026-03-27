"""
打包脚本：将代码走查智能体打包为可分发的 Windows 程序。
使用方法：python build.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
APP_NAME = "CodeReviewAgent"


def ensure_pyinstaller():
    """确保 PyInstaller 已安装"""
    try:
        import PyInstaller  # noqa: F401
        print("✓ PyInstaller 已安装")
    except ImportError:
        print("→ 正在安装 PyInstaller ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
        print("✓ PyInstaller 安装完成")


def create_launcher():
    """创建启动器入口脚本"""
    launcher = ROOT / "_launcher.py"
    launcher.write_text(
        '''\
"""观澜 SmartInsight 启动器 - PyInstaller 入口"""
import multiprocessing
import os
import sys
import webbrowser
import threading
from pathlib import Path

# PyInstaller 打包后 sys._MEIPASS 指向临时解压目录
# 但我们需要真正的 "应用目录" —— 即 .exe 所在目录
if getattr(sys, 'frozen', False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent

# 切换工作目录到应用目录
os.chdir(APP_DIR)

# 将 APP_DIR 加入 sys.path，确保能找到 server 等模块
sys.path.insert(0, str(APP_DIR))

# 确保 cppcheck 在 PATH 中
CPPCHECK_PATHS = [
    r"C:\\Program Files\\Cppcheck",
    r"C:\\Program Files (x86)\\Cppcheck",
]
for p in CPPCHECK_PATHS:
    if Path(p).is_dir() and p not in os.environ.get("PATH", ""):
        os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + p


def open_browser():
    """延迟打开浏览器"""
    import time
    time.sleep(2)
    webbrowser.open("http://127.0.0.1:8000")


def main():
    HOST = "127.0.0.1"
    PORT = 8000

    print("=" * 50)
    print("  代码智能审查工具 (观澜)")
    print("  SmartInsight")
    print("=" * 50)
    print(f"  应用目录: {APP_DIR}")
    print(f"  启动地址: http://{HOST}:{PORT}")
    print("  按 Ctrl+C 停止服务")
    print("=" * 50)

    # 后台打开浏览器
    threading.Thread(target=open_browser, daemon=True).start()

    import uvicorn
    uvicorn.run(
        "server:app",
        host=HOST,
        port=PORT,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
''',
        encoding="utf-8",
    )
    print(f"✓ 启动器已创建: {launcher}")
    return launcher


def build():
    """执行 PyInstaller 打包"""
    ensure_pyinstaller()
    launcher = create_launcher()
    try:
        # 需要打包进去的数据文件
        # PyInstaller --add-data 格式: "源路径;目标路径"
        data_files = [
            (str(ROOT / "web"), "web"),
            (str(ROOT / "config"), "config"),
            (str(ROOT / "config.py"), "."),
            (str(ROOT / "server.py"), "."),
            (str(ROOT / "xml_error_summary.py"), "."),
            (str(ROOT / "prompt"), "prompt"),
            (str(ROOT / "services"), "services"),
        ]

        # 需要隐式导入的模块（PyInstaller 无法自动检测的）
        hidden_imports = [
            "uvicorn",
            "uvicorn.logging",
            "uvicorn.loops",
            "uvicorn.loops.auto",
            "uvicorn.protocols",
            "uvicorn.protocols.http",
            "uvicorn.protocols.http.auto",
            "uvicorn.protocols.websockets",
            "uvicorn.protocols.websockets.auto",
            "uvicorn.lifespan",
            "uvicorn.lifespan.on",
            "uvicorn.lifespan.off",
            "fastapi",
            "fastapi.middleware",
            "fastapi.middleware.cors",
            "fastapi.responses",
            "fastapi.staticfiles",
            "starlette",
            "starlette.responses",
            "starlette.staticfiles",
            "starlette.middleware",
            "starlette.middleware.cors",
            "starlette.routing",
            "pydantic",
            "openai",
            "pygments",
            "pygments.lexers",
            "pygments.lexers.c_cpp",
            "pygments.formatters",
            "pygments.formatters.html",
            "multiprocessing",
            "xml.etree.ElementTree",
            "services.intelligent_analysis",
            "config",
            "xml_error_summary",
            "email.mime.multipart",
            "email.mime.text",
            "docx",
            "docx.api",
            "docx.document",
            "docx.opc",
            "docx.opc.constants",
            "docx.opc.package",
            "docx.opc.part",
            "docx.opc.pkgreader",
            "docx.opc.rel",
            "docx.package",
            "docx.parts",
            "docx.text",
            "docx.text.paragraph",
            "lxml",
            "lxml.etree",
            "lxml._elementpath",
        ]

        cmd = [
            sys.executable, "-m", "PyInstaller",
            "--name", APP_NAME,
            "--noconfirm",
            "--clean",
            "--console",     # 保留控制台窗口，方便查看日志
            "--icon", "NONE",
        ]

        for src, dst in data_files:
            cmd.extend(["--add-data", f"{src};{dst}"])

        for mod in hidden_imports:
            cmd.extend(["--hidden-import", mod])

        # 排除不需要的大型包
        excludes = ["tkinter", "matplotlib", "numpy", "pandas", "scipy", "PIL", "cv2", "torch"]
        for exc in excludes:
            cmd.extend(["--exclude-module", exc])

        cmd.append(str(launcher))

        print("\n→ 开始打包 ...")
        print(f"  命令: {' '.join(cmd[:6])} ...")
        subprocess.check_call(cmd, cwd=str(ROOT))

        # 确保 generated 目录存在
        dist_app = DIST_DIR / APP_NAME
        (dist_app / "generated" / "files").mkdir(parents=True, exist_ok=True)
        (dist_app / "generated" / "reports").mkdir(parents=True, exist_ok=True)

        print("\n" + "=" * 50)
        print(f"  ✓ 打包完成！")
        print(f"  输出目录: {dist_app}")
        print(f"  启动方式: 双击 {APP_NAME}.exe")
        print("=" * 50)
    finally:
        launcher.unlink(missing_ok=True)


if __name__ == "__main__":
    build()
