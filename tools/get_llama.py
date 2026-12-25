"""AI 실행기(llama.cpp)를 llm/ 폴더에 준비합니다. 실행: python3 tools/get_llama.py

윈도우·리눅스는 공식 빌드를 받아 내용을 확인한 뒤 필요한 파일만 꺼냅니다.
맥은 인텔용 공식 빌드가 없어, 두 종류 모두 소스에서 파일 하나짜리로 만듭니다(git, cmake 필요).
"""

import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

VERSION = "b13708"
URL = "https://github.com/ggml-org/llama.cpp/releases/download/%s/llama-%s-bin-" % (VERSION, VERSION)
PACKAGES = {
    "win32": ("win-cpu-x64.zip", "5c2bda405827d5008c9ad68ef8bedfe6f562dd5f79974b495f0dbd98ff09da2b"),
    "linux": ("ubuntu-x64.tar.gz", "547db3d043ef0ceaebd7cd1712b47fdb7031659474bbc95c065efc0cba1a26b3"),
}
OUT = Path(__file__).resolve().parent.parent / "llm"


def wanted(name):
    """서버를 돌리는 데 필요한 파일만."""
    if name.startswith("LICENSE") or name.startswith("llama-server"):
        return True
    base = name[3:] if name.startswith("lib") else name
    # 다른 llama 도구의 몸체는 빼고 서버의 것만 넣습니다.
    other_tool = base.startswith("llama-") and "-impl." in base and not base.startswith("llama-server")
    return (name.endswith(".dll") or ".so" in name) and not other_tool and "rpc" not in name


def unpack():
    asset, checksum = PACKAGES[sys.platform]
    with urllib.request.urlopen(URL + asset, timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != checksum:
        sys.exit("checksum mismatch: " + asset)
    if asset.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for name in archive.namelist():
                if wanted(name) and "/" not in name:
                    (OUT / name).write_bytes(archive.read(name))
        # 새로 설치한 윈도우에는 없을 수 있는 실행 라이브러리
        for name in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            shutil.copy(Path(os.environ["SystemRoot"]) / "System32" / name, OUT / name)
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            for member in archive.getmembers():
                name = Path(member.name).name
                if not wanted(name):
                    continue
                if member.issym():
                    os.symlink(Path(member.linkname).name, OUT / name)
                elif member.isfile():
                    (OUT / name).write_bytes(archive.extractfile(member).read())
                    (OUT / name).chmod(0o755)


def build():
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / "llama.cpp"
        subprocess.check_call(["git", "clone", "--depth", "1", "--branch", VERSION,
                               "https://github.com/ggml-org/llama.cpp", str(source)])
        subprocess.check_call([
            "cmake", "-S", str(source), "-B", str(source / "build"), "-DCMAKE_BUILD_TYPE=Release",
            "-DBUILD_SHARED_LIBS=OFF", "-DGGML_NATIVE=OFF", "-DGGML_OPENMP=OFF", "-DLLAMA_OPENSSL=OFF",
            "-DLLAMA_BUILD_UI=OFF", "-DLLAMA_USE_PREBUILT_UI=OFF", "-DLLAMA_BUILD_TESTS=OFF",
            "-DCMAKE_OSX_DEPLOYMENT_TARGET=12.0",
        ])
        subprocess.check_call(["cmake", "--build", str(source / "build"), "--target", "llama-server",
                               "--config", "Release", "-j", str(os.cpu_count() or 2)])
        shutil.copy(source / "build" / "bin" / "llama-server", OUT / "llama-server")
        shutil.copy(source / "LICENSE", OUT / "LICENSE")


if __name__ == "__main__":
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    build() if sys.platform == "darwin" else unpack()
    print(sorted(p.name for p in OUT.iterdir()))
