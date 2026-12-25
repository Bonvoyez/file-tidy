"""AI가 폴더를 고를 때 볼 문서 앞부분을 읽습니다. 컴퓨터 안에서만 읽습니다."""

import os
import re
import subprocess
import sys
import unicodedata
import zipfile
import zlib
from xml.etree import ElementTree

LIMIT = 10_000_000  # 이보다 큰 내용은 읽지 않습니다.
HWP_LIMIT = 50_000_000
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


# 맥에 들어 있는 기능(PDFKit, Vision)으로 PDF와 그림의 글자를 읽습니다. 경로는 인자로 넘깁니다.
# 글자가 거의 없는 PDF(스캔본 등)는 첫 쪽을 그림으로 그려 글자 인식을 합니다.
_MAC_SCRIPT = """
function recognize(image) {
  if (image.isNil() || !image.isValid) return '';
  const bitmap = $.NSBitmapImageRep.imageRepWithData(image.TIFFRepresentation);
  if (bitmap.isNil()) return '';
  const request = $.VNRecognizeTextRequest.alloc.init;
  request.recognitionLanguages = $(['ko-KR', 'en-US']);
  const handler = $.VNImageRequestHandler.alloc.initWithCGImageOptions(bitmap.CGImage, $({}));
  handler.performRequestsError($([request]), null);
  const found = request.results;
  let text = '';
  for (let i = 0; !found.isNil() && i < found.count; i++) {
    text += ObjC.unwrap(found.objectAtIndex(i).topCandidates(1).objectAtIndex(0).string) + '\\n';
  }
  return text;
}
function run(argv) {
  ObjC.import('PDFKit');
  ObjC.import('Vision');
  ObjC.import('AppKit');
  const url = $.NSURL.fileURLWithPath(argv[0]);
  if (argv[1] !== 'pdf') return recognize($.NSImage.alloc.initWithContentsOfURL(url)).slice(0, 4000);
  const doc = $.PDFDocument.alloc.initWithURL(url);
  if (doc.isNil() || doc.isLocked) return '';
  let text = '';
  for (let i = 0; i < Math.min(doc.pageCount, 5); i++) text += ObjC.unwrap(doc.pageAtIndex(i).string) + '\\n';
  if (text.trim().length < 400 && doc.pageCount > 0) {
    const seen = recognize(doc.pageAtIndex(0).thumbnailOfSizeForBox($.NSMakeSize(1600, 2200), $.kPDFDisplayBoxMediaBox));
    if (seen.length > text.trim().length) text = seen;
  }
  return text.slice(0, 4000);
}
"""

IMAGES = (".png", ".jpg", ".jpeg", ".heic", ".gif", ".bmp", ".tif", ".tiff", ".webp")
PLAIN = (".txt", ".md", ".csv")
OFFICE = (".docx", ".hwpx", ".pptx", ".xlsx")


def _mac(path, kind):
    result = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", _MAC_SCRIPT, str(path), kind],
                            capture_output=True, timeout=60)
    return result.stdout.decode("utf-8", "replace").splitlines()


def _hwp_streams(data):
    """hwp는 '복합 파일' 형식입니다. 목차를 따라가 (이름 → 내용을 꺼내는 함수)를 만듭니다."""
    def number(offset, size=4):
        return int.from_bytes(data[offset:offset + size], "little")

    sector, mini = 1 << number(30, 2), 1 << number(32, 2)
    if sector not in (512, 4096) or mini != 64:
        return None

    def block(index):
        return data[(index + 1) * sector:(index + 2) * sector]

    def numbers(raw):
        return [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]

    def chain(start, table):
        seen = []
        while start < len(table) and len(seen) <= len(table):
            seen.append(start)
            start = table[start]
        return seen

    # 목차표의 위치: 앞의 109개는 머리말에, 나머지(큰 파일)는 따로 이어진 칸에 있습니다.
    places, more = numbers(data[76:512]), number(68)
    for _ in range(min(number(72), len(data) // sector)):
        extra = numbers(block(more))
        if not extra:
            break
        places, more = places + extra[:-1], extra[-1]
    fat = [n for s in places[:number(44)] for n in numbers(block(s))]
    directory = b"".join(block(s) for s in chain(number(48), fat))
    entries = {}
    for at in range(0, len(directory) - 127, 128):
        raw = directory[at:at + 128]
        length = int.from_bytes(raw[64:66], "little")
        name = raw[:max(length - 2, 0)].decode("utf-16-le", "replace")
        entries.setdefault(name, (int.from_bytes(raw[116:120], "little"), int.from_bytes(raw[120:124], "little")))

    def read(name, limit=4_000_000):
        if name not in entries or "Root Entry" not in entries:
            return b""
        start, size = entries[name]
        size = min(size, limit)
        if size >= number(56):
            return b"".join(block(s) for s in chain(start, fat)[:size // sector + 1])[:size]
        # 작은 내용은 '작은 칸' 영역에 따로 모여 있습니다.
        small = b"".join(block(s) for s in chain(entries["Root Entry"][0], fat))
        table = [n for s in chain(number(60), fat) for n in numbers(block(s))]
        return b"".join(small[s * mini:(s + 1) * mini] for s in chain(start, table)[:size // mini + 1])[:size]

    return read


def _hwp_paragraph(raw):
    """본문 글자. 32보다 작은 값은 표·그림 자리 같은 표시라서 건너뜁니다."""
    units = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw) - 1, 2)]
    kept, at = bytearray(), 0
    while at < len(units):
        code = units[at]
        if code >= 32:
            kept += code.to_bytes(2, "little")
            at += 1
        elif code in (0, 10, 13) or code >= 24:
            at += 1
        else:
            if code == 9:
                kept += b" \0"
            at += 8  # 이 표시들은 여덟 칸을 차지합니다.
    return kept.decode("utf-16-le", "replace")


def _hwp_body(read, limit=5000):
    flags = int.from_bytes(read("FileHeader")[36:40], "little")
    if flags & 2:  # 암호가 걸린 문서
        return []
    lines, total = [], 0
    for section in range(50):
        raw = read("Section%d" % section)
        if not raw:
            break
        if flags & 1:  # 압축된 본문. 지나치게 커지지 않게 앞부분만 풉니다.
            raw = zlib.decompressobj(-15).decompress(raw, 4_000_000)
        at = 0
        while at + 4 <= len(raw) and total < limit:
            head = int.from_bytes(raw[at:at + 4], "little")
            tag, size = head & 0x3FF, head >> 20
            at += 4
            if size == 0xFFF:
                size, at = int.from_bytes(raw[at:at + 4], "little"), at + 4
            if tag == 67:  # 문단의 글자
                line = _hwp_paragraph(raw[at:at + size]).strip()
                if line:
                    lines.append(line)
                    total += len(line)
            at += size
        if total >= limit:
            break
    return lines


def _hwp(path):
    """본문을 읽고, 읽지 못하면 파일에 들어 있는 미리보기 글을 씁니다."""
    if path.stat().st_size > HWP_LIMIT:
        return []
    data = path.read_bytes()
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return []
    read = _hwp_streams(data)
    if read is None:
        return []
    try:
        lines = _hwp_body(read)
    except zlib.error:
        lines = []
    if lines:
        return lines
    preview = read("PrvText", 16384).decode("utf-16-le", "replace")
    return preview.replace("<", " ").replace(">", " ").splitlines()


def _office(path, ext):
    with zipfile.ZipFile(path) as archive:
        if ext in (".docx", ".hwpx"):
            root = _xml(archive, "word/document.xml" if ext == ".docx" else "Contents/section0.xml")
            return [
                "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
                for p in root.iter() if p.tag.endswith("}p")
            ]
        if ext == ".xlsx":
            members = ["xl/sharedStrings.xml"]
        else:  # pptx: 앞의 슬라이드부터
            members = ["ppt/slides/slide%d.xml" % n for n in range(1, 11)]
            members = [m for m in members if m in archive.namelist()]
        return [t.text or "" for m in members for t in _xml(archive, m).iter() if t.tag.endswith("}t")]


def _paragraphs(path, ext):
    if ext == ".pdf":
        return _mac(path, "pdf")
    if ext in IMAGES:
        return _mac(path, "image")
    if ext == ".hwp":
        return _hwp(path)
    if ext == ".zip":  # 압축파일은 안에 든 파일 이름을 내용으로 봅니다.
        with zipfile.ZipFile(path) as archive:
            return archive.namelist()[:100]
    if ext in (".doc", ".rtf"):
        result = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", str(path)],
                                capture_output=True, timeout=30)
        return result.stdout.decode("utf-8", "replace").splitlines()
    if ext in PLAIN:
        with open(path, "rb") as handle:
            data = handle.read(8192)
        for encoding in ("utf-8-sig", "cp949"):
            try:
                # 잘린 끝 글자 때문에 실패하지 않도록 마지막 줄은 버립니다.
                if len(data) == 8192:
                    data = data.rsplit(b"\n", 1)[0]
                return data.decode(encoding).splitlines()
            except UnicodeDecodeError:
                continue
        return []
    return _office(path, ext)


def readable(path):
    ext = path.suffix.lower()
    mac_only = IMAGES + (".pdf", ".doc", ".rtf")
    return ext in PLAIN + OFFICE + (".hwp", ".zip") or (sys.platform == "darwin" and ext in mac_only)


def text(path, limit=1500):
    """AI에게 보여 줄 문서 앞부분. 읽을 수 없으면 빈 글."""
    if not readable(path):
        return ""
    try:
        lines = _paragraphs(path, path.suffix.lower())
    except (OSError, ValueError, KeyError, RuntimeError, NotImplementedError, subprocess.TimeoutExpired,
            zipfile.BadZipFile, zlib.error, ElementTree.ParseError):
        return ""
    return "\n".join(line.strip() for line in lines if line.strip())[:limit]
