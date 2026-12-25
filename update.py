"""GitHub에 새 버전이 나왔는지 확인하고, 받아서 바로 바꿔 끼웁니다.

확인할 때는 최신 버전 번호와 받을 파일 정보만 읽고, 내 파일 정보는 보내지 않습니다.
바로 적용은 윈도우 exe와 맥 앱에서만 됩니다. 그 밖에는 내려받기 페이지를 엽니다.
"""

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import ai
from tidy import state_dir

VERSION = "1.3.3"  # 릴리스 태그(v1.3.3)와 맞춥니다.
TAG_URL = "https://api.github.com/repos/Bonvoyez/filessok/releases/tags/%s"
PAGE_URL = "https://github.com/Bonvoyez/filessok/releases/latest"
FILE_URL = "https://github.com/Bonvoyez/filessok/releases/download/%s/%s"


class UpdateError(Exception):
    pass


@dataclass
class Release:
    version: str
    name: str = ""      # 이 컴퓨터에 맞는 받을 파일 이름. 없으면 바로 적용하지 못합니다.
    url: str = ""
    size: int = 0       # size와 sha256은 눌렀을 때 details()가 채웁니다.
    sha256: str = ""

    @property
    def can_try_install(self):
        """이 앱이 스스로 바꿀 수 있는 곳에 있고 받을 파일이 있으면 True. 해시는 아직 모를 수 있습니다."""
        return bool(self.name and self.url and install_target() is not None)

    @property
    def can_install(self):
        return bool(self.can_try_install and self.size and self.sha256)


def _numbers(version):
    return tuple(int(part) for part in version.lstrip("v").split("."))


def asset_name(platform_name=None, machine=None):
    """이 컴퓨터에 맞는 릴리스 파일 이름. 맞는 것이 없으면 None."""
    platform_name = platform_name or sys.platform
    if platform_name == "win32":
        return "FileSsok-windows.exe"
    if platform_name == "darwin":
        return "FileSsok-mac-%s.zip" % ("apple-silicon" if (machine or platform.machine()) == "arm64" else "intel")
    return None


def install_target():
    """바꿔 끼울 앱 위치(윈도우는 exe 파일, 맥은 .app 폴더). 만든 앱이 아니거나 쓸 수 없으면 None."""
    if not getattr(sys, "frozen", False):
        return None  # 소스로 실행 중이면 바꿀 앱이 없습니다.
    exe = Path(sys.executable).resolve()
    if sys.platform == "win32":
        target = exe
    elif sys.platform == "darwin" and len(exe.parents) > 2 and exe.parents[2].suffix == ".app":
        target = exe.parents[2]
    else:
        return None
    return target if os.access(target.parent, os.W_OK) else None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _latest_tag():
    """'releases/latest' 페이지가 가리키는 태그. GitHub API가 아니라 시간당 횟수 제한이 없습니다."""
    request = urllib.request.Request(PAGE_URL, method="HEAD", headers={"User-Agent": "FileSsok"})
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ai._https_context()))
    try:
        opener.open(request, timeout=10)
    except urllib.error.HTTPError as error:
        location = error.headers.get("Location", "") if error.code in (301, 302, 303, 307, 308) else ""
        if "/releases/tag/" in location:
            return location.rsplit("/releases/tag/", 1)[1].split("?")[0]
    raise OSError("no latest release")


def check():
    """지금보다 새 버전이 있으면 Release, 없거나 확인하지 못하면 None."""
    try:
        tag = _latest_tag()
        if _numbers(tag) <= _numbers(VERSION):
            return None
        name = asset_name() or ""
        return Release(tag.lstrip("v"), name, FILE_URL % (tag, name) if name else "")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None  # 인터넷이 없어도 앱은 평소처럼 동작해야 합니다.


def details(release):
    """받을 파일의 크기와 SHA-256을 GitHub에서 읽어 채웁니다. 읽지 못하면 UpdateError."""
    try:
        request = urllib.request.Request(TAG_URL % ("v" + release.version), headers={"User-Agent": "FileSsok"})
        with urllib.request.urlopen(request, timeout=10, context=ai._https_context()) as response:
            assets = json.load(response).get("assets", [])
        item = next(a for a in assets if a.get("name") == release.name)
        digest = str(item.get("digest") or "")
        release.size = int(item["size"])
        release.sha256 = digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration) as error:
        raise UpdateError("cannot read the release details: %s" % error)
    if not release.size or not release.sha256:
        raise UpdateError("the release has no checksum")


def newer_version():
    """지금보다 새 버전이 있으면 그 번호, 없거나 확인하지 못하면 None."""
    release = check()
    return release.version if release else None


def update_dir():
    return state_dir() / "update"


def download(release, progress, stopped=lambda: False):
    """새 버전을 받아 크기와 SHA-256을 확인한 파일 위치를 돌려줍니다. 취소하면 None. progress(0~100)."""
    if not release.can_install:
        raise UpdateError("this build cannot update itself")
    folder = update_dir()
    try:
        shutil.rmtree(folder, ignore_errors=True)  # 지난번에 남은 것은 지웁니다.
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / release.name
        partial = target.with_name(target.name + ".part")
        digest, done = hashlib.sha256(), 0
        request = urllib.request.Request(release.url, headers={"User-Agent": "FileSsok"})
        with urllib.request.urlopen(request, timeout=60, context=ai._https_context()) as response:
            with open(partial, "wb") as handle:
                while not stopped():
                    block = response.read(1 << 20)
                    if not block:
                        break
                    handle.write(block)
                    digest.update(block)
                    done += len(block)
                    progress(min(100, 100 * done // release.size))
        if stopped():
            shutil.rmtree(folder, ignore_errors=True)
            return None
        if done != release.size or digest.hexdigest() != release.sha256:
            shutil.rmtree(folder, ignore_errors=True)
            raise UpdateError("downloaded file is damaged")
        os.replace(partial, target)
        return target
    except OSError as error:
        raise UpdateError(str(error))


def windows_script(new, target):
    """앱이 꺼질 때까지 기다렸다가 파일을 바꾸고 다시 켜는 배치 파일 내용. (UTF-8, 한글 경로 가능)"""
    new, target = str(new).replace("%", "%%"), str(target).replace("%", "%%")  # 배치 파일에서 %는 두 번 적습니다.
    return "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        "set tries=0",
        ":retry",
        'move /y "%s" "%s" >nul 2>nul && goto done' % (new, target),
        "set /a tries+=1",
        "if %tries% geq 90 exit /b 1",
        "%SystemRoot%\\System32\\ping.exe -n 2 127.0.0.1 >nul",  # 1초 쉼. timeout은 PATH나 입력 상태에 따라 안 돌 수 있습니다.
        "goto retry",
        ":done",
        'start "" "%s"' % target,
        '(goto) 2>nul & del "%~f0"',
        "",
    ])


MAC_SCRIPT = """#!/bin/sh
# $1 앱 프로세스 번호, $2 새 앱, $3 지금 앱
n=0
while kill -0 "$1" 2>/dev/null && [ "$n" -lt 90 ]; do sleep 1; n=$((n+1)); done
rm -rf "$3.old"
if mv "$3" "$3.old"; then
  if mv "$2" "$3"; then rm -rf "$3.old"; else mv "$3.old" "$3"; fi
fi
xattr -dr com.apple.quarantine "$3" 2>/dev/null
open "$3"
rm -f "$0"
"""


def _unpack_mac(archive):
    """받은 zip에서 새 FileSsok.app의 위치. 앱 모양이 아니면 UpdateError."""
    folder = archive.parent / "app"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    result = subprocess.run(["/usr/bin/ditto", "-x", "-k", str(archive), str(folder)], capture_output=True)
    apps = [p for p in folder.glob("*.app") if (p / "Contents" / "MacOS").is_dir()]
    if result.returncode != 0 or len(apps) != 1:
        raise UpdateError("downloaded archive is not an app")
    return apps[0]


def apply(downloaded):
    """받은 새 버전으로 바꾸는 일을 따로 시작합니다. 시작하면 이 앱은 바로 끝내야 합니다."""
    target = install_target()
    if target is None:
        raise UpdateError("this build cannot update itself")
    try:
        if sys.platform == "win32":
            script = downloaded.with_name("apply.bat")
            script.write_text(windows_script(downloaded, target), encoding="utf-8", newline="")
            env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")  # 새 앱이 이 앱의 임시 폴더를 쓰지 않게
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            subprocess.Popen(["cmd", "/c", str(script)], env=env, creationflags=flags, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            new_app = _unpack_mac(downloaded)
            script = downloaded.with_name("apply.sh")
            script.write_text(MAC_SCRIPT, encoding="utf-8")
            script.chmod(0o755)
            subprocess.Popen(["/bin/sh", str(script), str(os.getpid()), str(new_app), str(target)],
                             start_new_session=True, close_fds=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as error:
        raise UpdateError(str(error))
