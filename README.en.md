<p align="center"><img src="assets/icon.png" width="128" alt="FileTidy icon"></p>

# FileTidy

[한국어](README.md) | **English**

A desktop app that moves the files piling up in your Downloads folder or Desktop into folders by type.
**Nothing moves until you have checked the preview, and you can undo it.**

- File names and contents never leave your computer. No internet, account or fee needed.
- The current version uses fixed rules, not AI.

> The app starts in Korean. Press **English** at the top right to switch; folders created from then on get English names.

## Download

| Your computer | File |
|---|---|
| Windows | [FileTidy-windows.exe](https://github.com/Bonvoyez/file-tidy/releases/latest/download/FileTidy-windows.exe) |
| Mac, Apple Silicon (M1 or later) | [FileTidy-mac-apple-silicon.zip](https://github.com/Bonvoyez/file-tidy/releases/latest/download/FileTidy-mac-apple-silicon.zip) |
| Mac, Intel | [FileTidy-mac-intel.zip](https://github.com/Bonvoyez/file-tidy/releases/latest/download/FileTidy-mac-intel.zip) |

## First launch

The app has no paid Apple or Microsoft signature, so your computer warns you the first time. Make sure you downloaded it from this repository. All the code is here to read.

- **Windows:** on "Windows protected your PC", choose `More info` > `Run anyway`.
- **Mac:** unzip, move `FileTidy.app` to Applications and open it. If blocked, press `Done` (not `Move to Trash`), then go to **System Settings > Privacy & Security** and choose `Open Anyway`. Allow folder access when asked.

## How to use

1. Try **Practice folder** first. It holds fake files that you can add, delete and edit; your changes are kept. Rules you choose there don't apply to your real folders.
2. Pick a folder: **Downloads**, **Desktop** or **Other folder…**.
3. Check the **Preview** tab.
4. Press **③ Tidy**.
5. See the **Results** tab. Press **Undo** to reverse the last run, or **Undo all** to reverse every run in that folder.

In the preview: click the `Include` cell to leave a file out, click the `New name` cell to keep the original name, use `Rename` to type a name, or `Show in folder`.

## Sorting rules

By default files are sorted by type:

| English folder | Korean folder | Files |
|---|---|---|
| Pictures | 사진 | jpg, png, heic, gif … |
| Videos | 동영상 | mp4, mov, mkv … |
| Music | 음악 | mp3, wav, m4a … |
| Documents | 문서 | pdf, docx, hwp, pptx, xlsx, txt … |
| Archives | 압축파일 | zip, 7z, rar … |
| Installers | 설치파일 | exe, msi, dmg, pkg … |
| Needs review | 확인 필요 | unknown types |

Optional, and remembered between runs:

- **Word packs:** homework, receipts and contracts, résumés, screenshots
- **Your own words:** "if the name contains this word, use this folder"
- **Shared names:** suggests a folder when three or more file names start the same; only the ones you check are grouped, and they are remembered. Checking a short and a long name makes two folder levels
- **Title suggestions:** for meaningless names (`untitled`, `download (3)`) in txt, md, docx and hwpx files, suggests the first line as the name

## Safety

- Your files are moved, never deleted or overwritten. The one exception is `Delete` in the practice folder, which only removes files there.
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
