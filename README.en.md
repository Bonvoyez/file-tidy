<p align="center"><img src="assets/icon.png" width="128" alt="FileTidy icon"></p>

# FileTidy

[한국어](README.md) | **English**

A desktop app that moves the files piling up in your Downloads folder or Desktop into folders by type.
**Nothing moves until you have checked the preview, and you can undo it.**

- File names and contents never leave your computer. No internet, account or fee needed.
- The current version uses fixed rules, not AI.

> **The app's screens and the folder names it creates are in Korean only.** Button names are shown below in Korean with their meaning.

## Download

| Your computer | File |
|---|---|
| Windows | [FileTidy-windows.exe](https://github.com/Bonvoyez/file-tidy/releases/latest/download/FileTidy-windows.exe) |
| Mac, Apple Silicon (M1 or later) | [FileTidy-mac-apple-silicon.zip](https://github.com/Bonvoyez/file-tidy/releases/latest/download/FileTidy-mac-apple-silicon.zip) |
| Mac, Intel | [FileTidy-mac-intel.zip](https://github.com/Bonvoyez/file-tidy/releases/latest/download/FileTidy-mac-intel.zip) |

## First launch

The app is not code-signed, so your computer warns you the first time. Make sure you downloaded it from this repository.

- **Windows:** on "Windows protected your PC", choose `More info` > `Run anyway`.
- **Mac:** unzip, move `FileTidy.app` to Applications and open it. If blocked, go to **System Settings > Privacy & Security** and choose `Open Anyway`. Allow folder access when asked.

## How to use

1. Try **연습용 폴더** (practice folder) first. It holds fake files only.
2. Pick a folder: **다운로드 폴더** (Downloads), **바탕화면** (Desktop) or **다른 폴더…** (other).
3. Check the **미리보기** (preview) tab.
4. Press **③ 정리하기** (tidy).
5. See the **정리 결과** (results) tab. Press **되돌리기** (undo) to revert.

In the preview: click the `넣기` (include) cell to leave a file out, click the `새 이름` (new name) cell to keep the original name, use `이름 수정` (rename) to type a name, or `위치 열기` (show in folder).

## Sorting rules

By default files are sorted by type:

| Folder | Meaning | Files |
|---|---|---|
| 사진 | Pictures | jpg, png, heic, gif … |
| 동영상 | Videos | mp4, mov, mkv … |
| 음악 | Music | mp3, wav, m4a … |
| 문서 | Documents | pdf, docx, hwp, pptx, xlsx, txt … |
| 압축파일 | Archives | zip, 7z, rar … |
| 설치파일 | Installers | exe, msi, dmg, pkg … |
| 확인 필요 | Needs a look | unknown types |

Optional, and remembered between runs:

- **Word packs:** homework, receipts and contracts, résumés, screenshots
- **Your own words:** "if the name contains this word, use this folder"
- **Shared names:** suggests the longest name shared by three or more files, with an optional second folder level
- **Title suggestions:** for meaningless names (`무제`, `download (3)`) in txt, md, docx and hwpx files, suggests the first line as the name

## Safety

- Your files are moved, never deleted or overwritten.
- Folders, shortcuts, hidden files and unfinished downloads are left alone.
- Your home folder, whole drives and code projects (`.git`, `.hg`, `.svn`) are refused.
- Undo removes only the empty folders the app created.
- On a Mac, each file keeps its "Date Added".

## Limits

- Try it on unimportant files or a copy first.
- Moving a file can break programs that refer to it by path.
- Windows has passed automated tests only; nobody has checked its screen by eye.
- The undo history and settings, including file names and paths, are stored in `.file-tidy` in your home folder.

Report problems in [Issues](https://github.com/Bonvoyez/file-tidy/issues), hiding any personal information in file names.

## For developers

Python 3.9+ with Tk 8.6+, standard library only. Run `python3 app.py`; test with `python3 -m unittest -v`.
