"""GitHub에 새 버전이 나왔는지 확인합니다. 최신 버전 번호만 읽고, 내 파일 정보는 보내지 않습니다."""

import json
import urllib.request

import ai

VERSION = "1.3.1"  # 릴리스 태그(v1.3.1)와 맞춥니다.
LATEST_URL = "https://api.github.com/repos/Bonvoyez/filessok/releases/latest"
PAGE_URL = "https://github.com/Bonvoyez/filessok/releases/latest"


def _numbers(version):
    return tuple(int(part) for part in version.lstrip("v").split("."))


def newer_version():
    """지금보다 새 버전이 있으면 그 번호, 없거나 확인하지 못하면 None."""
    try:
        request = urllib.request.Request(LATEST_URL, headers={"User-Agent": "FileSsok"})
        with urllib.request.urlopen(request, timeout=10, context=ai._https_context()) as response:
            tag = json.load(response)["tag_name"]
        return tag.lstrip("v") if _numbers(tag) > _numbers(VERSION) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None  # 인터넷이 없어도 앱은 평소처럼 동작해야 합니다.
