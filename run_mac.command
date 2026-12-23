#!/bin/bash
# 더블클릭하면 파일 정리 도구가 열립니다.
cd "$(dirname "$0")" || exit 1
for python in /usr/local/bin/python3 /opt/homebrew/bin/python3 python3; do
    if "$python" -c 'import tkinter, sys; sys.exit(tkinter.TkVersion < 8.6)' >/dev/null 2>&1; then
        exec "$python" app.py
    fi
done
echo "화면을 띄울 수 있는 파이썬이 없습니다."
echo "https://www.python.org/downloads/ 에서 파이썬을 설치한 뒤 다시 실행해 주세요."
read -r -p "Enter 키를 누르면 닫힙니다."
