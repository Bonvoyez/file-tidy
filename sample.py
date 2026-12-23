"""연습·시험용 가짜 파일이 든 폴더를 만듭니다."""

import tempfile
from pathlib import Path

import i18n

SAMPLE_FILES = [
    "가족사진.jpg", "회의록.docx", "3월 영수증.pdf", "역사 과제.hwp", "자료모음.zip",
    "program-setup.exe", "app.dmg", "스크린샷 2026-01-01.png", "노래.mp3",
    "이상한파일.xyz", "메모", "영화.mp4.crdownload", ".숨김설정", "게임 바로가기.lnk",
    "통계학_1주차.pdf", "통계학_2주차.pdf", "통계학 정리.docx", "무제.txt",
]
CONTENTS = {"무제.txt": "가을 여행 계획\n숙소와 교통편 정리"}


ENGLISH_FILES = [
    "family photo.jpg", "meeting notes.docx", "March receipt.pdf", "history homework.hwp", "materials.zip",
    "program-setup.exe", "app.dmg", "screenshot 2026-01-01.png", "song.mp3",
    "strange file.xyz", "memo", "movie.mp4.crdownload", ".hidden-settings", "game shortcut.lnk",
    "statistics_week1.pdf", "statistics_week2.pdf", "statistics summary.docx", "untitled.txt",
]
CONTENTS["untitled.txt"] = "Autumn trip plan\nHotels and transport"


def fill_sample(folder):
    """없는 연습 파일만 만듭니다. 이미 있거나 정리돼 옮겨진 파일은 건드리지 않습니다."""
    english = i18n.lang == "en"
    existing = {path.name for path in folder.rglob("*")}
    for name in ENGLISH_FILES if english else SAMPLE_FILES:
        if name not in existing:
            text = CONTENTS.get(name, ("Practice file: " if english else "연습용 파일: ") + name)
            (folder / name).write_text(text, encoding="utf-8")
    (folder / ("my folder" if english else "내 폴더")).mkdir(exist_ok=True)


def make_sample():
    """시험용 임시 폴더."""
    folder = Path(tempfile.mkdtemp(prefix="practice-" if i18n.lang == "en" else "정리연습-"))
    fill_sample(folder)
    return folder


def is_practice(state, folder):
    """연습용 폴더(언어별 두 곳)인지."""
    return Path(folder) in (state / "practice", state / "연습용")


def practice_folder(state, create=True):
    """사용자가 마음대로 고쳐 볼 수 있는 연습용 폴더. 다음에 열어도 그대로입니다."""
    folder = state / ("practice" if i18n.lang == "en" else "연습용")
    if create and not folder.exists():
        folder.mkdir(parents=True)
        fill_sample(folder)
    return folder
