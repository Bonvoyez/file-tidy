"""연습·시험용 가짜 파일이 든 폴더를 만듭니다."""

import tempfile
from pathlib import Path

SAMPLE_FILES = [
    "가족사진.jpg", "회의록.docx", "3월 영수증.pdf", "역사 과제.hwp", "자료모음.zip",
    "program-setup.exe", "app.dmg", "스크린샷 2026-01-01.png", "노래.mp3",
    "이상한파일.xyz", "메모", "영화.mp4.crdownload", ".숨김설정", "게임 바로가기.lnk",
    "통계학_1주차.pdf", "통계학_2주차.pdf", "통계학 정리.docx", "무제.txt",
]
CONTENTS = {"무제.txt": "가을 여행 계획\n숙소와 교통편 정리"}


def make_sample():
    folder = Path(tempfile.mkdtemp(prefix="정리연습-"))
    for name in SAMPLE_FILES:
        (folder / name).write_text(CONTENTS.get(name, "연습용 파일: " + name), encoding="utf-8")
    (folder / "내 폴더").mkdir()
    return folder
