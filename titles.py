"""뜻 없는 파일 이름에 붙일 제목을 문서 안에서 찾습니다. 컴퓨터 안에서만 읽습니다."""

import os
import re
import unicodedata
import zipfile
from xml.etree import ElementTree

from options import FORBIDDEN

LIMIT = 10_000_000  # 이보다 큰 내용은 읽지 않습니다.
MEANINGLESS = re.compile(
    r"(img|dsc|scan|document|download|untitled|새 ?문서|새 텍스트 문서|다운로드|무제|제목 ?없음|문서)?"
    r"[\d _\-()]*"
)


def is_meaningless(stem):
    return MEANINGLESS.fullmatch(unicodedata.normalize("NFC", stem).casefold()) is not None


def _xml(archive, member):
    if archive.getinfo(member).file_size > LIMIT:
        raise ValueError("too large")
    data = archive.read(member)
    if b"<!DOCTYPE" in data:
        raise ValueError("unexpected")
    return ElementTree.fromstring(data)


def _paragraphs(path, ext):
    if ext in (".txt", ".md"):
        with open(path, "rb") as handle:
            data = handle.read(4096)
        for encoding in ("utf-8-sig", "cp949"):
            try:
                # 잘린 끝 글자 때문에 실패하지 않도록 마지막 줄은 버립니다.
                if len(data) == 4096:
                    data = data.rsplit(b"\n", 1)[0]
                return data.decode(encoding).splitlines()
            except UnicodeDecodeError:
                continue
        return []
    with zipfile.ZipFile(path) as archive:
        root = _xml(archive, "word/document.xml" if ext == ".docx" else "Contents/section0.xml")
    return [
        "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
        for p in root.iter() if p.tag.endswith("}p")
    ]


def clean(line):
    line = "".join(" " if c in FORBIDDEN or ord(c) < 32 else c for c in line)
    return " ".join(line.split()).strip(" .#-_=*")[:40].rstrip(" .")


def suggest(path):
    """새 파일 이름(확장자 포함) 또는 None."""
    stem, ext = os.path.splitext(path.name)
    if ext.lower() not in (".txt", ".md", ".docx", ".hwpx") or not is_meaningless(stem):
        return None
    try:
        for line in _paragraphs(path, ext.lower()):
            title = clean(line)
            if len(title) >= 2 and not is_meaningless(title):
                return title + ext
    except (OSError, ValueError, KeyError, RuntimeError, NotImplementedError, zipfile.BadZipFile, ElementTree.ParseError):
        pass
    return None
