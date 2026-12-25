"""AI가 폴더를 고를 때 볼 문서 앞부분을 읽습니다. 컴퓨터 안에서만 읽습니다."""

import base64
import html
import json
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
# 글자 그대로 읽는 파일: 문서, 설정, 프로그램 코드, 자막
PLAIN = (".txt", ".md", ".csv", ".tsv", ".log", ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg",
         ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".kt", ".c", ".h", ".cpp", ".hpp", ".cs", ".go", ".rs",
         ".rb", ".php", ".swift", ".sql", ".sh", ".bat", ".ps1", ".css", ".scss", ".r", ".m", ".tex", ".bib",
         ".srt", ".smi", ".vtt", ".lua", ".dart", ".vue", ".svelte")
MARKUP = (".html", ".htm", ".xhtml")
OFFICE = (".docx", ".docm", ".hwpx", ".pptx", ".pptm", ".xlsx", ".xlsm")
OPENDOC = (".odt", ".ods", ".odp")
OLD_OFFICE = (".doc", ".xls", ".ppt")
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


# 윈도우에 들어 있는 글자 인식(Windows.Media.Ocr)으로 그림과 PDF를 읽습니다. 경로와 종류는 환경 변수로 넘깁니다.
# PDF는 첫 두 쪽을 그림으로 그려서 읽습니다. 한국어 인식기가 없으면 영어, 그것도 없으면 사용자 언어를 씁니다.
_WIN_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$path = $env:FILE_TIDY_PATH
$kind = $env:FILE_TIDY_KIND
$methods = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$ask = ($methods | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$askAction = ($methods | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
function Wait($op, $type) {
  $task = $ask.MakeGenericMethod($type).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result
}
foreach ($name in 'Windows.Storage.StorageFile, Windows.Storage', 'Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams',
    'Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging', 'Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging',
    'Windows.Graphics.Imaging.BitmapTransform, Windows.Graphics.Imaging', 'Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr',
    'Windows.Media.Ocr.OcrResult, Windows.Media.Ocr', 'Windows.Globalization.Language, Windows.Globalization') {
  $null = [Type]::GetType($name + ', ContentType=WindowsRuntime')
}
$file = Wait ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
$engine = $null
foreach ($tag in 'ko', 'en-US') {
  $lang = New-Object Windows.Globalization.Language($tag)
  if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($lang)) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
    if ($engine) { break }
  }
}
if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if (-not $engine) { exit 3 }
function Recognize($stream) {
  $decoder = Wait ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $max = [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
  if ($decoder.PixelWidth -gt $max -or $decoder.PixelHeight -gt $max) {
    $scale = [Math]::Min($max / $decoder.PixelWidth, $max / $decoder.PixelHeight)
    $transform = New-Object Windows.Graphics.Imaging.BitmapTransform
    $transform.ScaledWidth = [uint32]($decoder.PixelWidth * $scale)
    $transform.ScaledHeight = [uint32]($decoder.PixelHeight * $scale)
    $bitmap = Wait ($decoder.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied, $transform, [Windows.Graphics.Imaging.ExifOrientationMode]::RespectExifOrientation, [Windows.Graphics.Imaging.ColorManagementMode]::DoNotColorManage)) ([Windows.Graphics.Imaging.SoftwareBitmap])
  } else {
    $bitmap = Wait ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
  }
  $result = Wait ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
  ($result.Lines | ForEach-Object { $_.Text }) -join "`n"
}
if ($kind -ne 'pdf') {
  Recognize (Wait ($file.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType]))
} else {
  $null = [Type]::GetType('Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType=WindowsRuntime')
  $null = [Type]::GetType('Windows.Data.Pdf.PdfPageRenderOptions, Windows.Data.Pdf, ContentType=WindowsRuntime')
  $doc = Wait ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
  $parts = @()
  for ($i = 0; $i -lt [Math]::Min($doc.PageCount, 2); $i++) {
    $page = $doc.GetPage($i)
    $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    $options = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $options.DestinationWidth = 1700
    $askAction.Invoke($null, @($page.RenderToStreamAsync($stream, $options))).Wait(-1) | Out-Null
    $parts += Recognize $stream
    $page.Dispose()
  }
  $parts -join "`n"
}
"""


def _win(path, kind):
    shell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    script = base64.b64encode(_WIN_SCRIPT.encode("utf-16-le")).decode()
    result = subprocess.run(
        [shell, "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
        capture_output=True, timeout=60, stdin=subprocess.DEVNULL, creationflags=0x08000000,  # 창을 띄우지 않음
        env=dict(os.environ, FILE_TIDY_PATH=str(path), FILE_TIDY_KIND=kind),
    )
    return result.stdout.decode("utf-8-sig", "replace").splitlines() if result.returncode == 0 else []


def _scan(path, kind):
    """그림이나 PDF 속 글자. 글자가 거의 없으면(사진 등) 읽은 것으로 치지 않습니다."""
    lines = _mac(path, kind) if sys.platform == "darwin" else _win(path, kind) if sys.platform == "win32" else []
    return lines if len(re.sub(r"\s", "", "".join(lines))) >= 8 else []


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
        if ext in (".docx", ".docm", ".hwpx"):
            root = _xml(archive, "Contents/section0.xml" if ext == ".hwpx" else "word/document.xml")
            return [
                "".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
                for p in root.iter() if p.tag.endswith("}p")
            ]
        if ext in (".xlsx", ".xlsm"):
            members = ["xl/sharedStrings.xml"]
        else:  # pptx: 앞의 슬라이드부터
            members = ["ppt/slides/slide%d.xml" % n for n in range(1, 11)]
            members = [m for m in members if m in archive.namelist()]
        return [t.text or "" for m in members for t in _xml(archive, m).iter() if t.tag.endswith("}t")]


def _decode(data, truncated):
    """글자 파일의 앞부분을 글로 바꿉니다. 글자 파일이 아니면(0이 섞인 바이너리 등) None."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if b"\0" in data:
        return None
    for encoding, tail in (("utf-8-sig", 3), ("cp949", 1)):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError as error:
            if truncated and error.start >= len(data) - tail:  # 읽다가 잘린 마지막 글자 때문에 실패한 것
                return data[:error.start].decode(encoding)
    return None


def _head(path, size=8192):
    with open(path, "rb") as handle:
        data = handle.read(size + 1)
    return _decode(data[:size], len(data) > size) or ""


def _strip_tags(text):
    text = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", text)
    text = re.sub(r"(?s)<!--.*?-->", " ", text)
    text = re.sub(r"(?s)</?(p|div|br|li|tr|h\d|section|article)\b[^>]*>", "\n", text)
    return html.unescape(re.sub(r"(?s)<[^>]*>", " ", text))


def _markup(path):
    raw = _head(path, 300_000)
    title = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw)
    return ([html.unescape(title.group(1))] if title else []) + _strip_tags(raw).splitlines()


def _ipynb(path):
    """노트북은 설명 글을 먼저, 코드는 그다음에 보여 줍니다."""
    if path.stat().st_size > LIMIT:
        return []
    notebook = json.loads(path.read_bytes().decode("utf-8-sig"))
    cells = notebook.get("cells") or [c for sheet in notebook.get("worksheets", []) for c in sheet.get("cells", [])]
    notes, code = [], []
    for cell in cells:
        source = cell.get("source", cell.get("input", ""))
        lines = "".join(source).splitlines() if isinstance(source, list) else str(source).splitlines()
        (notes if cell.get("cell_type") in ("markdown", "heading") else code).extend(lines[:12])
        if len(notes) > 60 and len(code) > 40:
            break
    return [line.lstrip("# ").strip() for line in notes[:80]] + code[:60]


_RTF_SKIP = ("fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "themedata", "datastore",
             "listtable", "listoverridetable", "rsidtbl", "generator", "latentstyles", "fldinst", "objdata")


def _rtf(path):
    raw = path.read_bytes()[:1_500_000].decode("latin-1")
    out, pending, stack, skip = [], bytearray(), [], 0
    pattern = re.compile(r"\\'([0-9a-fA-F]{2})|\\u(-?\d+)\??|\\([a-zA-Z]+)(-?\d+)? ?|\\(.)|([{}])|([^\\{}]+)", re.S)

    def flush():
        if pending:
            out.append(pending.decode("cp949", "replace"))
            pending.clear()

    for m in pattern.finditer(raw):
        hexa, uni, word, _, symbol, brace, plain = m.groups()
        if hexa:
            if not skip:
                pending.append(int(hexa, 16))
            continue
        flush()
        if brace == "{":
            stack.append(skip)
        elif brace == "}":
            skip = stack.pop() if stack else 0
        elif word:
            if word in _RTF_SKIP:
                skip = 1
            elif not skip and word in ("par", "line", "sect", "page"):
                out.append("\n")
            elif not skip and word == "tab":
                out.append(" ")
        elif symbol == "*":
            skip = 1
        elif uni and not skip:
            out.append(chr(int(uni) % 65536))
        elif plain and not skip:
            out.append(plain.replace("\r", "").replace("\n", ""))
        elif symbol and not skip and symbol in "{}\\":
            out.append(symbol)
    flush()
    return "".join(out).splitlines()


def _opendoc(path):
    with zipfile.ZipFile(path) as archive:
        root = _xml(archive, "content.xml")
    return ["".join(p.itertext()) for p in root.iter() if p.tag.endswith("}p") or p.tag.endswith("}h")]


def _epub(path):
    lines = []
    with zipfile.ZipFile(path) as archive:
        pages = sorted(n for n in archive.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
        for name in pages[:6]:
            if archive.getinfo(name).file_size <= LIMIT:
                lines += _strip_tags(archive.read(name)[:300_000].decode("utf-8", "replace")).splitlines()
            if len(lines) > 80:
                break
    return lines


def _ole(path, names):
    """옛 오피스 파일(복합 파일)에서 이름이 names 중 하나인 내용 덩어리."""
    if path.stat().st_size > HWP_LIMIT:
        return None, b""
    data = path.read_bytes()
    if data[:8] != OLE_MAGIC:
        return None, b""
    read = _hwp_streams(data)
    if read is None:
        return None, b""
    for name in names:
        body = read(name)
        if body:
            return read, body
    return read, b""


def _doc(path):
    """워드 97~2003 문서: 본문 조각 목록(piece table)을 따라 글자를 모읍니다."""
    read, word = _ole(path, ("WordDocument",))
    if len(word) < 0x1AA:
        return []
    table = read("1Table" if int.from_bytes(word[10:12], "little") & 0x200 else "0Table")
    start, length = int.from_bytes(word[0x1A2:0x1A6], "little"), int.from_bytes(word[0x1A6:0x1AA], "little")
    clx, at = table[start:start + length], 0
    while at + 3 <= len(clx) and clx[at] == 1:  # 서식 정보는 건너뜁니다.
        at += 3 + int.from_bytes(clx[at + 1:at + 3], "little")
    if at + 5 > len(clx) or clx[at] != 2:
        return []
    plc = clx[at + 5:at + 5 + int.from_bytes(clx[at + 1:at + 5], "little")]
    count = (len(plc) - 4) // 12
    positions = [int.from_bytes(plc[i * 4:i * 4 + 4], "little") for i in range(count + 1)]
    text = []
    for i in range(count):
        piece = plc[(count + 1) * 4 + i * 8:(count + 1) * 4 + i * 8 + 8]
        place, chars = int.from_bytes(piece[2:6], "little"), positions[i + 1] - positions[i]
        if not 0 < chars < 200_000:
            continue
        if place & 0x40000000:  # 한 글자가 1바이트로 저장된 조각
            first = (place & 0x3FFFFFFF) // 2
            text.append(word[first:first + chars].decode("cp1252", "replace"))
        else:
            text.append(word[place:place + chars * 2].decode("utf-16-le", "replace"))
        if sum(map(len, text)) > 6000:
            break
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", "".join(text)).replace("\r", "\n").splitlines()


def _xls(path):
    """엑셀 97~2003: 시트 이름과 문자열 표(shared string table)의 앞부분."""
    _, book = _ole(path, ("Workbook", "Book"))
    sheets, table, collecting, at = [], bytearray(), False, 0
    while at + 4 <= len(book) and len(table) < 200_000:
        kind, size = int.from_bytes(book[at:at + 2], "little"), int.from_bytes(book[at + 2:at + 4], "little")
        body, at = book[at + 4:at + 4 + size], at + 4 + size
        if kind == 0x0085 and len(body) > 8:  # 시트 이름
            wide = body[7] & 1
            sheets.append(body[8:8 + body[6] * (2 if wide else 1)].decode("utf-16-le" if wide else "cp1252", "replace"))
        elif kind == 0x00FC:
            table, collecting = bytearray(body[8:]), True
        elif kind == 0x003C and collecting:
            table += body
        elif collecting:
            break
    strings, i = [], 0
    while i + 3 <= len(table) and len(strings) < 300:
        chars, flags, i = table[i] | table[i + 1] << 8, table[i + 2], i + 3
        runs = extra = 0
        if flags & 8:
            runs, i = int.from_bytes(table[i:i + 2], "little"), i + 2
        if flags & 4:
            extra, i = int.from_bytes(table[i:i + 4], "little"), i + 4
        width = 2 if flags & 1 else 1
        value = table[i:i + chars * width].decode("utf-16-le" if width == 2 else "cp1252", "replace")
        i += chars * width + runs * 4 + extra
        if re.search(r"[\x00-\x08\x0b-\x1f]", value):  # 이어진 칸에 걸쳐 어긋난 것은 여기서 멈춥니다.
            break
        strings.append(value)
    return sheets + strings


def _ppt(path):
    """파워포인트 97~2003: 슬라이드 속 글자 상자만 모읍니다."""
    _, deck = _ole(path, ("PowerPoint Document",))
    lines, at = [], 0
    while at + 8 <= len(deck) and len(lines) < 200:
        version, kind, size = int.from_bytes(deck[at:at + 2], "little"), int.from_bytes(deck[at + 2:at + 4], "little"), int.from_bytes(deck[at + 4:at + 8], "little")
        if version & 0xF == 0xF:  # 다른 덩어리를 담은 덩어리는 안으로 들어갑니다. 서식 틀과 발표자 노트는 건너뜁니다.
            at += 8 + size if kind in (0x03F8, 0x03F0, 0x0FC9) else 8
            continue
        body, at = deck[at + 8:at + 8 + size], at + 8 + size
        if kind == 0x0FA0:
            lines += body.decode("utf-16-le", "replace").replace("\r", "\n").splitlines()
        elif kind == 0x0FA8:
            lines += body.decode("cp1252", "replace").replace("\r", "\n").splitlines()
    return lines


def _paragraphs(path, ext):
    if ext == ".pdf" or ext in IMAGES:
        return _scan(path, "pdf" if ext == ".pdf" else "image")
    if ext == ".hwp":
        return _hwp(path)
    if ext == ".zip":  # 압축파일은 안에 든 파일 이름을 내용으로 봅니다.
        with zipfile.ZipFile(path) as archive:
            return archive.namelist()[:100]
    if ext == ".ipynb":
        return _ipynb(path)
    if ext in MARKUP:
        return _markup(path)
    if ext == ".epub":
        return _epub(path)
    if ext in OPENDOC:
        return _opendoc(path)
    if ext in (".doc", ".rtf"):
        lines = _doc(path) if ext == ".doc" else _rtf(path)
        if not lines and sys.platform == "darwin":
            lines = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", str(path)],
                                   capture_output=True, timeout=30).stdout.decode("utf-8", "replace").splitlines()
        return lines
    if ext == ".xls":
        return _xls(path)
    if ext == ".ppt":
        return _ppt(path)
    if ext in PLAIN:
        return _head(path).splitlines()
    return _office(path, ext)


def readable(path):
    ext = path.suffix.lower()
    scan = IMAGES + (".pdf",) if sys.platform in ("darwin", "win32") else ()
    return ext in (PLAIN + MARKUP + OFFICE + OPENDOC + OLD_OFFICE + scan
                   + (".hwp", ".zip", ".ipynb", ".epub", ".rtf"))


def text(path, limit=1500):
    """AI에게 보여 줄 문서 앞부분. 읽을 수 없으면 빈 글."""
    if not readable(path):
        return ""
    try:
        lines = _paragraphs(path, path.suffix.lower())
    except Exception:  # 깨진 파일은 얼마든지 있습니다. 못 읽으면 이름만으로 판단하면 되므로 어떤 오류든 빈 글로 둡니다.
        return ""
    return "\n".join(line.strip() for line in lines if line.strip())[:limit]
