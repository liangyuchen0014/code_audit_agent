#!/usr/bin/env bash
# 打包脚本

# 清理旧的打包文件
echo "清理旧的 dist 目录..."
rm -rf ../dist
mkdir ../dist

# 拷贝主要文件
echo "拷贝主要文件..."
cp ../server.py ../dist/
cp -r ../services ../dist/
cp ../app.js ../dist/
cp ../index.html ../dist/
cp ../styles.css ../dist/

# 可根据需要添加更多文件

echo "打包完成，文件在 dist 目录。"
