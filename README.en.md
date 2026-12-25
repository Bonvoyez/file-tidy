<p align="center"><img src="assets/icon.png" width="128" alt="FileTidy icon"></p>

# FileTidy

[한국어](README.md) | **English**

A desktop app that moves the files piling up in your Downloads folder or Desktop into folders by type.
**Nothing moves until you have checked the preview, and you can undo it.**

- File names and contents never leave your computer. No account or fee needed.
- Files are sorted by fixed rules. Optionally, an [AI that runs on your own computer](#sort-more-with-ai-optional) can sort further.

> The app starts in Korean. Press **English** at the bottom left to switch; folders created from then on get English names.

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

1. Try **Practice folder** on the left first. It holds fake files that you can add, delete and edit; your changes are kept. Settings you choose there don't apply to your real folders.
2. Pick a folder on the left: **Downloads**, **Desktop** or **Other folder…**.
3. Check the list, **grouped by the folder** each file will go to.
4. Press **Tidy** at the bottom right.
5. Check the results. Under **↩ Undo**, choose `Undo the last tidy` or `Undo all`.

In the list: click a file's or folder's checkbox to leave it out. Double-click or right-click a file to rename it, show where it is, or keep its original name.

## Sorting rules

Choose these under **⚙ Sorting settings** at the bottom left.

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

## Sort more with AI (optional)

> Not in the downloadable app yet; it arrives with the next release.

It reads the meaning of file names and suggests folders such as `School`, `Work`, `Finance`, `Travel`, `Health` and `Career`. There is nothing else to install. The AI runs on your computer: **file names are never sent out, and file contents are not given to the AI.**

1. Choose a folder in the app and press **Sort more with AI**.
2. The first time, it asks to download the AI model (about 1.3GB). Only this needs the internet.
3. In the preview, check the rows marked `AI suggestion` and uncheck any you want to leave out. Nothing moves until you press tidy, and undo works as usual.

- Change the folder list in the `AI folders` box under **⚙ Sorting settings**, separated by commas.
- Files matched by your words, packs or shared names, installers, music, videos and meaningless names are not sent to the AI.
- **The AI can be wrong.** On our own test names, 80-95% of its suggestions were right, and it leaves some files alone when unsure.
- It needs about 1.5GB of disk space and about 2GB of spare memory, and can take a few seconds per file on a slow computer.
- The model is stored in `.file-tidy/models` in your home folder. If you delete it, it is downloaded again.
- Uses [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT) and [Qwen3.5-2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF) (Apache 2.0).

## Safety

- Your files are moved, never deleted or overwritten. The one exception is `Delete` in the practice folder, which only removes files there.
- Folders, shortcuts, hidden files and unfinished downloads are left alone.
- Your home folder, whole drives and code projects (`.git`, `.hg`, `.svn`) are refused.
- Undo removes only the empty folders the app created.
- On a Mac, each file keeps its "Date Added".

## Limits

- The AI feature was tested on Linux, not yet on macOS or Windows.
- Try it on unimportant files or a copy first.
- Moving a file can break programs that refer to it by path.
- Windows has passed automated tests only; nobody has checked its screen by eye.
- The undo history and settings, including file names and paths, are stored in `.file-tidy` in your home folder.

Report problems in [Issues](https://github.com/Bonvoyez/file-tidy/issues), hiding any personal information in file names.

## For developers

Python 3.9+ with Tk 8.6+, standard library only. Run `python3 app.py`; test with `python3 -m unittest -v`. For the AI feature, run `python3 tools/get_llama.py` first; measure model accuracy with `python3 tools/ai_eval.py`.
