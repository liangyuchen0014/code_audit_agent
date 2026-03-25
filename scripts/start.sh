#!/usr/bin/env bash
# 启动服务脚本

# 激活虚拟环境
if [ -f "../.venv/Scripts/activate" ]; then
    source ../.venv/Scripts/activate
fi

# 启动 FastAPI 服务
python ../server.py
