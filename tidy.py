"""정리/되돌리기 핵심 기능. 표준 라이브러리만 쓰며 네트워크를 사용하지 않습니다."""

import json
import os
import re
import stat
import sys
import time
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path

import macdate
import titles
from i18n import tr
from options import Options, folder_name_problem
from rules import EXTENSION_RULES, INSTALLER_FOLDER, PACKS, REVIEW_FOLDER

APP_DIR = Path(__file__).resolve().parent

PARTIAL_SUFFIXES = (
    ".crdownload", ".part", ".partial", ".download", ".opdownload",
    ".tmp", ".!ut", ".bc!", ".aria2", ".ytdl",
)
SHORTCUT_SUFFIXES = (".lnk", ".url", ".webloc", ".desktop")
SYSTEM_NAMES = ("desktop.ini", "thumbs.db")
PROJECT_MARKERS = (".git", ".hg", ".svn")  # 이 표시가 있으면 코드 프로젝트

_EXT_TO_FOLDER = {
    "." + ext: folder for folder, exts in EXTENSION_RULES.items() for ext in exts.split()
}

MAC_DATALESS = 0x40000000  # iCloud에만 있고 이 컴퓨터에는 내용이 없는 파일


@dataclass
class Move:
    src: Path
    dst: Path
    folder: str
    reason: str
    identity: tuple = ()
    name: str = ""       # 옮긴 뒤의 이름 (번호를 붙이기 전)
    title: str = ""      # 제목 제안. 사용자가 고른 파일만 적용합니다.


@dataclass
class Plan:
    root: Path
    moves: list = field(default_factory=list)
    skipped: list = field(default_factory=list)  # (이름, 이유)


@dataclass
class Result:
    moved: list = field(default_factory=list)     # (원래 위치, 새 위치)
    problems: list = field(default_factory=list)  # (이름, 이유)


def state_dir():
    """되돌리기 기록을 두는 곳."""
    return Path(os.environ.get("FILE_TIDY_HOME") or Path.home() / ".file-tidy")


def standard_folder(kind):
    """'Downloads' 또는 'Desktop'의 실제 위치. 윈도우는 OneDrive 등으로 옮겨졌을 수 있습니다."""
    if sys.platform == "win32":
        import winreg

        value = {"Desktop": "Desktop", "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}"}[kind]
        key = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
                return Path(os.path.expandvars(winreg.QueryValueEx(handle, value)[0]))
        except OSError:
            pass
    return Path.home() / kind


def check_root(root):
    """정리하면 안 되는 폴더면 ValueError."""
    root = Path(root).resolve()
    if not root.is_dir():
        raise ValueError(tr("폴더를 찾을 수 없습니다."))
    home = Path.home().resolve()
    if root == home or root in home.parents or root == Path(root.anchor):
        raise ValueError(tr("홈 폴더나 드라이브 전체는 정리할 수 없습니다. 그 안의 폴더를 골라 주세요."))
    for folder in (root, *root.parents):
        if folder == home:
            break  # 홈 폴더 자체를 git으로 관리하는 경우는 막지 않습니다.
        if any(os.path.lexists(folder / marker) for marker in PROJECT_MARKERS):
            raise ValueError(tr("코드 프로젝트 폴더는 정리할 수 없습니다. 파일을 옮기면 프로젝트가 깨질 수 있습니다."))
    return root


def _normalize(name):
    # 맥은 한글 파일 이름을 자모 분리(NFD) 형태로 주는 경우가 있어 합쳐서 비교합니다.
    return unicodedata.normalize("NFC", name).casefold()


def _has_word(name, word):
    word = _normalize(word)
    if word.isascii():
        return re.search(r"(?<![a-z])" + re.escape(word) + r"(?![a-z])", name) is not None
    return word in name


def classify(filename, chosen=None):
    """(폴더 이름, 이유). 설치파일 > 직접 추가한 단어 > 켠 묶음 > 확장자 순서입니다."""
    chosen = chosen or Options()
    name = _normalize(filename)
    stem, ext = os.path.splitext(name)
    by_extension = _EXT_TO_FOLDER.get(ext)
    if by_extension != INSTALLER_FOLDER:
        # 긴 단어가 더 구체적이므로 먼저 봅니다.
        rules = [(folder, word) for word, folder in sorted(chosen.words, key=lambda pair: -len(pair[0]))]
        rules += [
            (tr(folder), word)
            for pack, folders in PACKS.items() if pack in chosen.packs
            for folder, words in folders.items()
            for word in words
        ]
        for folder, word in rules:
            if _has_word(stem, word):
                return folder, tr("이름에 '%s'") % word
    if by_extension:
        return tr(by_extension), tr("%s 파일") % ext
    if ext:
        return tr(REVIEW_FOLDER), tr("%s는 모르는 종류") % ext
    return tr(REVIEW_FOLDER), tr("확장자가 없음")


GENERIC_WORDS = {"img", "dsc", "scan", "copy", "final", "screenshot", "kakaotalk", "최종", "수정", "수정본", "복사본", "사본", "다운로드", "무제", "스크린샷", "화면"}


def _phrases(stem):
    """단어 경계에서 자른 모든 연속 구절. 'a_b_c'면 a, b, c, a_b, b_c, a_b_c."""
    spans = [m.span() for m in re.finditer(r"[^\s_\-()\[\].,+]+", stem)]
    found = set()
    for first, (start, _) in enumerate(spans):
        for _, end in spans[first:]:
            phrase = stem[start:end]
            words = re.split(r"[\s_\-()\[\].,+]+", phrase)
            meaningful = any(w not in GENERIC_WORDS and not w.isdigit() and len(w) >= 2 for w in words)
            if meaningful and folder_name_problem(phrase) is None:
                found.add(phrase)
    return found


def suggest_words(plan, chosen, minimum=3, limit=4):
    """파일 이름에 겹치는 구절 [(구절, 파일 수)]. 폴더로 묶을지 물어볼 때 씁니다.

    같은 파일들에 겹치는 구절이 여럿이면 가장 긴 것만 남깁니다.
    더 짧은 구절은 파일이 더 많이 묶일 때만 따로 보여 줍니다.
    """
    used = [_normalize(word) for word, _ in chosen.words]
    stems = [os.path.splitext(_normalize(m.src.name))[0] for m in plan.moves]
    files = {}
    for index, stem in enumerate(stems):
        for phrase in _phrases(stem):
            files.setdefault(phrase, set()).add(index)
    longest = {}
    for phrase, group in sorted(files.items()):
        key = frozenset(group)
        if len(key) >= minimum and len(phrase) > len(longest.get(key, "")):
            longest[key] = phrase
    found = []
    for group, phrase in longest.items():
        # 내 단어나 켠 묶음이 이미 그만큼 구체적으로 담당하는 파일들이면 묻지 않습니다.
        covered = all(plan.moves[i].reason.startswith(tr("이름에 '%s'").split("%s")[0]) for i in group)
        part_of_used = any(_has_word(word, phrase) for word in used)
        extends_used = any(_has_word(phrase, word) for word in used)
        if phrase not in used and not part_of_used and (extends_used or not covered):
            found.append((phrase, len(group)))
    found.sort(key=lambda item: (-item[1], -len(item[0]), item[0]))
    return found[:limit]


def suggest_nested(plan, chosen, found):
    """[(바깥 단어, 바깥 폴더, 안쪽 단어, 안쪽 파일 수)]. 바깥이 파일을 더 많이 묶을 때만."""
    stems = [os.path.splitext(_normalize(m.src.name))[0] for m in plan.moves]
    count = lambda word: sum(1 for stem in stems if _has_word(stem, word))
    outers = [(word, folder) for word, folder in chosen.words if "/" not in folder]
    outers += [(phrase, phrase) for phrase, _ in found]
    nested = []
    for inner, number in found:
        fits = [
            (word, folder) for word, folder in outers
            if _normalize(word) != inner and _has_word(inner, word) and count(word) > number
        ]
        if fits:
            word, folder = max(fits, key=lambda pair: count(pair[0]))
            nested.append((word, folder, inner, number))
    return nested


def _is_cloud_only(path):
    """iCloud·OneDrive에만 있는 파일. 읽으면 내려받게 됩니다."""
    info = os.lstat(path)
    # 뒤의 두 값은 윈도우의 '열 때 내려받기', '데이터를 읽을 때 내려받기' 표시입니다.
    return bool(
        getattr(info, "st_flags", 0) & MAC_DATALESS
        or getattr(info, "st_file_attributes", 0) & (0x00040000 | 0x00400000)
    )


def with_title(move, chosen):
    """제목 제안을 적용한 이동. 폴더도 새 이름 기준으로 다시 정합니다."""
    folder, why = classify(move.title, chosen)
    root = move.src.parent
    if _folder_problem(root, root / folder):
        return move
    return replace(move, name=move.title, folder=folder, reason=why, dst=free_path(root / folder / move.title))


def _is_mac_alias(path, info):
    if sys.platform != "darwin" or info.st_size > 1_000_000:
        return False
    if getattr(info, "st_flags", 0) & MAC_DATALESS:
        return False  # 읽으면 iCloud에서 내려받게 되므로 읽지 않습니다.
    try:
        with open(path, "rb") as handle:
            head = handle.read(12)
    except OSError:
        return False
    return head[:4] == b"book" and head[8:12] == b"mark"


def skip_reason(path):
    """건드리지 말아야 하면 이유를, 옮겨도 되면 None."""
    path = Path(path)
    name = path.name
    lower = name.lower()
    try:
        info = os.lstat(path)
    except OSError:
        return tr("읽을 수 없음")
    attributes = getattr(info, "st_file_attributes", 0)
    hidden_bits = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
    if (
        name.startswith(".")
        or name.startswith("~$")
        or lower in SYSTEM_NAMES
        or attributes & hidden_bits
        or getattr(info, "st_flags", 0) & getattr(stat, "UF_HIDDEN", 0x8000)
    ):
        return tr("숨김 파일")
    if stat.S_ISLNK(info.st_mode) or lower.endswith(SHORTCUT_SUFFIXES):
        return tr("바로가기")
    if lower.endswith(PARTIAL_SUFFIXES):
        return tr("내려받는 중인 파일")
    if stat.S_ISDIR(info.st_mode):
        return tr("폴더")
    if not stat.S_ISREG(info.st_mode):
        return tr("일반 파일이 아님")
    # 파이어폭스 등은 빈 '파일.pdf'와 '파일.pdf.part'를 함께 만듭니다.
    if any(os.path.lexists(str(path) + suffix) for suffix in PARTIAL_SUFFIXES):
        return tr("내려받는 중인 파일")
    if path.parent.resolve() == APP_DIR:
        return tr("정리 도구 자신의 파일")
    # 앱(.exe)으로 만든 경우, 다운로드 폴더에 둔 자기 자신을 옮기지 않습니다.
    if getattr(sys, "frozen", False) and path.resolve() == Path(sys.executable).resolve():
        return tr("정리 도구 자신의 파일")
    if _is_mac_alias(path, info):
        return tr("바로가기")
    return None


def _identity(path):
    info = os.lstat(path)
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _numbered(name, number):
    stem, ext = os.path.splitext(name)
    if stem.lower().endswith(".tar"):
        stem, ext = stem[:-4], stem[-4:] + ext
    return "%s (%d)%s" % (stem, number, ext)


def free_path(target, reserved=()):
    """겹치지 않는 이름. 이미 있으면 '이름 (1).확장자' 식으로 바꿉니다."""
    candidate, number = target, 0
    while os.path.lexists(candidate) or _normalize(str(candidate)) in reserved:
        number += 1
        candidate = target.with_name(_numbered(target.name, number))
    return candidate


def _levels(root, folder):
    """root 아래에서 folder까지의 폴더들. 바깥쪽부터."""
    return [p for p in reversed([folder, *folder.parents]) if root in p.parents]


def _folder_problem(root, folder):
    for level in _levels(root, folder):
        problem = _level_problem(level)
        if problem:
            return problem
    return None


def _level_problem(folder):
    if not os.path.lexists(folder):
        return None
    is_junction = getattr(os.lstat(folder), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    if folder.is_symlink() or is_junction and folder.resolve() != folder.absolute():
        return tr("'%s'이(가) 바로가기라서 옮기지 않음") % folder.name
    if not folder.is_dir():
        return tr("'%s'이라는 파일이 있어 폴더를 만들 수 없음") % folder.name
    return None


def make_plan(root, chosen=None):
    """아무것도 바꾸지 않고, 어떤 파일이 어디로 갈지만 계산합니다."""
    chosen = chosen or Options()
    root = check_root(root)
    plan = Plan(root)
    reserved = set()
    for name in sorted(os.listdir(root), key=_normalize):
        path = root / name
        reason = skip_reason(path)
        if reason is None:
            folder, why = classify(name, chosen)
            reason = _folder_problem(root, root / folder)
        if reason is not None:
            plan.skipped.append((name, reason))
            continue
        dst = free_path(root / folder / name, reserved)
        reserved.add(_normalize(str(dst)))
        title = ""
        if chosen.titles and not _is_cloud_only(path):
            title = titles.suggest(path) or ""
        plan.moves.append(Move(path, dst, folder, why, _identity(path), name, title))
    return plan


def move_no_overwrite(src, dst):
    """덮어쓰지 않고 옮기며, 맥의 '추가된 날짜'는 그대로 둡니다."""
    added = macdate.get(src)
    _rename_no_overwrite(src, dst)
    macdate.put(dst, added)


def _rename_no_overwrite(src, dst):
    """dst가 이미 있으면 FileExistsError. 어떤 경우에도 덮어쓰지 않습니다."""
    if os.name == "nt":
        os.rename(src, dst)  # 윈도우의 rename은 덮어쓰지 않습니다.
        return
    # 맥의 rename은 덮어쓰므로, 덮어쓰지 않는 link로 먼저 새 이름을 만듭니다.
    try:
        os.link(src, dst)
    except FileExistsError:
        raise
    except OSError:
        # link를 지원하지 않는 디스크(USB의 exFAT 등)
        if os.path.lexists(dst):
            raise FileExistsError(str(dst))
        os.rename(src, dst)
        return
    try:
        os.unlink(src)
    except OSError:
        os.unlink(dst)  # 방금 만든 두 번째 이름만 취소. 원본은 그대로입니다.
        raise


def _move_to_free_name(src, wanted, before_move=lambda dst: None):
    for _ in range(100):
        dst = free_path(wanted)
        before_move(dst)
        try:
            move_no_overwrite(src, dst)
            return dst
        except FileExistsError:
            continue
    raise FileExistsError(str(wanted))


def _history_dir():
    return state_dir() / "history"


def _write_line(handle, data):
    handle.write(json.dumps(data) + "\n")
    handle.flush()


def execute(plan):
    """미리보기에 나온 파일만 옮깁니다. 옮기기 전에 먼저 기록을 남깁니다."""
    result = Result()
    if not plan.moves:
        return result
    _history_dir().mkdir(parents=True, exist_ok=True)
    # 파일 이름 순서 = 정리한 순서. 윈도우 시계가 같은 값을 줘도 겹치지 않게 합니다.
    used = [int(p.stem) for p in _history_dir().iterdir() if p.stem.isdigit()]
    log = _history_dir() / ("%020d.jsonl" % max([time.time_ns()] + [n + 1 for n in used]))
    with open(log, "x", encoding="utf-8") as handle:
        _write_line(handle, {"root": str(plan.root), "time": time.time()})
        made = []
        for index, move in enumerate(plan.moves):
            name = move.src.name
            try:
                if skip_reason(move.src) is not None or _identity(move.src) != move.identity:
                    result.problems.append((name, tr("미리보기 이후 파일이 바뀌어 건너뜀")))
                    continue
                problem = _folder_problem(plan.root, move.dst.parent)
                if problem:
                    result.problems.append((name, problem))
                    continue
                for level in _levels(plan.root, move.dst.parent):
                    if not os.path.lexists(level):
                        # "done": -1 은 이전 버전이 이 줄을 무시하게 하기 위한 값입니다.
                        _write_line(handle, {"done": -1, "made": str(level)})
                        made.append(str(level))
                        level.mkdir(exist_ok=True)

                def record(dst, move=move, index=index):
                    _write_line(handle, {
                        "id": index, "src": str(move.src), "dst": str(dst),
                        "file": list(move.identity[:2]),
                        "stamp": list(move.identity[2:]),
                    })

                # 원래 이름을 기준으로 다시 번호를 매깁니다. 'a (1) (1)'처럼 되지 않게.
                dst = _move_to_free_name(move.src, move.dst.parent / (move.name or name), record)
                _write_line(handle, {"done": index})
                result.moved.append((move.src, dst))
            except OSError as error:
                result.problems.append((name, tr("옮기지 못함: %s") % (error.strerror or error)))
    if not result.moved:
        _remove_empty(made)
        os.replace(log, log.with_suffix(".empty"))
    return result


def _read_log(log):
    header, entries, made = None, {}, []
    with open(log, encoding="utf-8") as handle:
        for line in handle:
            try:
                data = json.loads(line)
            except ValueError:
                continue  # 저장 도중 꺼져서 잘린 줄
            if "root" in data:
                header = data
            elif "made" in data:
                made.append(data["made"])
            elif "done" in data:
                if data["done"] in entries:
                    entries[data["done"]]["done"] = True
            else:
                entries[data["id"]] = data
    if header:
        header["made"] = made + header.get("made", [])
    return header, list(entries.values())


def _remove_empty(folders):
    """우리가 만든 폴더 중 빈 것만 지웁니다. 다른 파일이 하나라도 있으면 남습니다."""
    # 안쪽 폴더부터 지워야 바깥 폴더가 비게 됩니다.
    for folder in sorted(map(Path, folders), key=lambda p: len(p.parts), reverse=True):
        try:
            if folder.is_symlink():
                continue
            # 맥의 Finder가 저절로 만드는 .DS_Store만 있으면 빈 폴더로 봅니다.
            if os.listdir(folder) == [".DS_Store"]:
                os.unlink(folder / ".DS_Store")
            os.rmdir(folder)  # 비어 있지 않으면 실패합니다.
        except OSError:
            pass


def last_run(root):
    """이 폴더에서 되돌릴 수 있는 가장 최근 정리. 없으면 None."""
    root = str(Path(root).resolve())
    for log in sorted(_history_dir().glob("*.jsonl"), reverse=True):
        header, entries = _read_log(log)
        if header and header["root"] == root and entries:
            return {"log": log, "time": header["time"], "header": header, "entries": entries}
    return None


def _was_moved(entry):
    """기록의 새 위치에 우리가 옮긴 바로 그 파일이 있으면 True."""
    if not os.path.lexists(entry["dst"]):
        return False
    identity = _identity(entry["dst"])
    if list(identity[:2]) == entry["file"]:
        return True
    # USB 등은 다시 연결하면 파일 번호가 바뀔 수 있어, 크기와 수정 시각이 같으면 인정합니다.
    return list(identity[2:]) == entry.get("stamp")


def edited_name(filename, stem):
    """확장자는 그대로 두고 이름만 바꾼 파일 이름. 쓸 수 없으면 ValueError."""
    problem = folder_name_problem(stem, 150, tr("파일 이름"))
    if problem:
        raise ValueError(problem)
    return stem + os.path.splitext(filename)[1]


def rename(root, path, stem):
    """정리한 파일의 이름을 고칩니다. 되돌리기 기록도 함께 고쳐, 원래 이름으로 돌아갈 수 있습니다."""
    path = Path(path)
    target = path.with_name(edited_name(path.name, stem))
    run = last_run(root)
    entry = next((e for e in run["entries"] if e["dst"] == str(path)), None) if run else None
    if entry is None or not _was_moved(entry):
        raise ValueError(tr("파일이 옮겨졌거나 바뀌어 이름을 고칠 수 없습니다."))
    if target == path:
        return path
    if os.path.lexists(target):
        raise ValueError(tr("같은 이름의 파일이 이미 있습니다."))
    identity = _identity(path)
    move_no_overwrite(path, target)
    with open(run["log"], "a", encoding="utf-8") as handle:
        _write_line(handle, {
            "id": entry["id"], "src": entry["src"], "dst": str(target),
            "file": list(identity[:2]), "stamp": list(identity[2:]),
        })
        _write_line(handle, {"done": entry["id"]})
    return target


def reveal_command(path, platform=sys.platform):
    """파일이 있는 곳을 탐색기/Finder로 여는 명령."""
    if platform == "win32":
        return 'explorer /select,"%s"' % path  # 윈도우 파일 이름에는 따옴표가 들어갈 수 없습니다.
    if platform == "darwin":
        return ["open", "-R", str(path)]
    return ["xdg-open", str(Path(path).parent)]


def undo(root):
    """가장 최근 정리를 되돌립니다. 원래 이름이 그새 생겼으면 번호를 붙입니다."""
    result = Result()
    run = last_run(root)
    if run is None:
        return result
    remaining = []
    for entry in reversed(run["entries"]):
        src, dst = Path(entry["src"]), Path(entry["dst"])
        try:
            if not _was_moved(entry):
                if not os.path.lexists(src):
                    reason = tr("다른 파일로 바뀌어 있어 그대로 둠") if os.path.lexists(dst) else tr("파일이 옮겨졌거나 없어져 되돌리지 못함")
                    result.problems.append((src.name, reason))
                continue
            src.parent.mkdir(parents=True, exist_ok=True)
            restored = _move_to_free_name(dst, src)
            result.moved.append((dst, restored))
            if restored.name != src.name:
                result.problems.append((src.name, tr("같은 이름이 있어 '%s'(으)로 되돌림") % restored.name))
        except OSError as error:
            remaining.append(entry)  # 열려 있는 파일 등은 다시 시도할 수 있게 남깁니다.
            result.problems.append((src.name, tr("되돌리지 못함: %s") % (error.strerror or error)))
    log = run["log"]
    if remaining:
        temp = log.with_suffix(".writing")
        with open(temp, "w", encoding="utf-8") as handle:
            _write_line(handle, run["header"])
            for entry in reversed(remaining):
                done = entry.pop("done", False)
                _write_line(handle, entry)
                if done:
                    _write_line(handle, {"done": entry["id"]})
        os.replace(temp, log)
    else:
        _remove_empty(run["header"].get("made", []))
        os.replace(log, log.with_suffix(".undone"))
    return result
