> ⚠️ This project was developed with AI assistance. The code and documentation may contain inaccuracies — please verify before use.
> Music obtained through this project remains the property of its original copyright holders; do not redistribute it or use it commercially.

> ⚠️ **Windows users**: as of v1.0.4 **no pre-built Windows binary is published**; please run from source
> (`git clone`, then `python main.py`). Python 3.8+ and an ffmpeg that provides `ffplay` must both be on `PATH`.
> On Windows only ffmpeg is supported — mpv and mpg123 are not supported there at all.
> Windows support will remain experimental for the foreseeable future.
>
> ⚠️ **On Windows you must run the program inside Windows Terminal**: when the program detects that it is
> running under **conhost** (the legacy console host behind `cmd.exe` / classic PowerShell), it **refuses to
> start** and asks you to install Windows Terminal (<https://aka.ms/terminal>) — this is a redrawing TUI and
> rendering it under conhost causes a lot of trouble. If you really want conhost, add `--conhost` to force
> startup (a prominent warning is shown first) — **no support is provided for any error you hit there**.

# SharkWave

<p align="center"><img src="icon.png" alt="SharkWave" width="110"></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-blue.svg" alt="License: GPL-3.0"></a>
  <img src="https://img.shields.io/badge/python-3.8%2B-3C873A.svg" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey.svg" alt="Linux | macOS | Windows">
</p>

**English** | [简体中文](README.md)

A NetEase Cloud Music terminal player driven entirely by **Python**. Throw away the mouse —
commands and keyboard navigation do everything.
It adapts to many sizes: from a small window in the corner to a full-screen immersive view, SharkWave
fits each one with its own TUI flavour.
There is no big-data feed pushing you forward; it is as plain as the software of the internet pioneer era.
The program body has **not a single third-party Python library** — every feature is implemented in-house.
Drop the pile of heavy pip dependencies: all you need is the source, Python and mpv, and it runs.

> The program body only uses the pure-standard-library part of `python-qrcode` to generate the QR code
> for the QR-code login; the source is bundled. This is the only third-party code in the program.

![SharkWave narrow minimal layout](screenshots/preview-narrow.png)

![SharkWave wide two-column layout](screenshots/preview-wide.png)

**Current version: v1.0.9**

**Licensing: code under GPL-3.0, documentation and preview images under CC BY-NC-SA 4.0**
The code may be freely used, modified and redistributed (commercial use included),
provided derivative works are also released under GPL-3.0.
The documentation and terminal preview images are covered by CC BY-NC-SA 4.0
(**non-commercial purposes only**). See
[License and Disclaimer](#7-license-and-disclaimer) and [LICENSE](LICENSE).

```bash
python3 main.py
```

> Only Python 3.8+ is required. Audio output requires one of `mpv` / `ffmpeg` / `mpg123` to be installed;
> if none is present, the player falls back to *simulated playback* — progress, lyrics and the queue work normally, but no audio is produced.

---

## Table of Contents

- **[0. Preface: why choose it](#0-preface)**
- **[1. Quick Start](#1-quick-start)**
  - [Playback backends](#playback-backends)
  - [Pre-built executables](#pre-built-executables)
- **[2. Command Overview](#2-command-overview)**
  - [Playback control](#playback-control)
    - [Search types](#search-types)
  - [Download](#download)
    - [Cover art](#cover-art)
    - [Lyrics](#lyrics)
    - [Quality](#quality)
    - [Directory layout for playlists and albums](#directory-layout-for-playlists-and-albums)
  - [Discovering music](#discovering-music)
    - [add: adding a song to a playlist](#add-adding-a-song-to-a-playlist)
  - [Lyrics and information](#lyrics-and-information)
  - [Account](#account)
  - [Interface and miscellaneous](#interface-and-miscellaneous)
  - [Command syntax conventions](#command-syntax-conventions)
- **[3. Interface Details](#3-interface-details)**
  - [3.1 Themes](#31-themes)
- **[4. Configuration and Data](#4-configuration-and-data)**
  - [Data storage paths per platform](#data-storage-paths-per-platform)
  - [4.1 Interface Language](#41-interface-language)
- **[5. FAQ](#5-faq)**
- **[6. Project Layout and Tests](#6-project-layout-and-tests)**
  - [Module breakdown](#module-breakdown)
- **[7. License and Disclaimer](#7-license-and-disclaimer)**
  - [Licensing at a glance](#licensing-at-a-glance)
  - [Source code: GPL-3.0](#source-code-gpl-30)
  - [Documentation and preview images: CC BY-NC-SA 4.0](#documentation-and-preview-images-cc-by-nc-sa-40)
  - [Application icon](#application-icon)
  - [Third-party components](#third-party-components)
  - [Disclaimer](#disclaimer)

---

## 0. Preface

### Why choose it
Why choose it.

I know — it is not the best `NetEase` `terminal` `player` out there. In fact, I still would not
recommend you use it, unless you are this kind of user:

* you like terminal software
* you like a clean interface
* you hate flashy stuff
* you just want to sit quietly and listen to music on your own
* you don't want to be swept along by NetEase's feed — you want to decide what to listen to

If that happens to be you, maybe keep reading.

### Because — it is pure

* This is a pure Python program. Not a single line of C++, Go, Java, Rust or any other language.
  Everything you see — the characters jumping in the window, the retro wave progress bar, the
  familiar scrolling lyrics — is done by Python.
* This is a program born purely for **music**. No information flood coming at you, no recommended
  playlists dragging you forward, no gaudy animations. Everything here is designed to listen to music.
* This is a **keyboard-only** program. No mouse needed: one input line, and you can master it.
  I know this is not an advantage in the eyes of many — just like Vim and VSCode, what I build is
  software for the people who use the former.
* This is a purely **service-oriented** program. No messy config, no files scattered around.
  Everything lives in this small folder and in the place where configs are properly kept.
  You can spend two minutes installing it, and one minute deleting it — completely, leaving no trace.

### Because — it is fast

Python programs seem to be born slow. In absolute terms, Python is several orders of magnitude
slower than Rust or C++. But software is used by people, and for people the difference is not
between 100 ms and 1000 ms — it is between 1 second and 5 seconds. No cache, clean and simple.

### Because — it is AI-written

This is the funniest reason of all. AI-written programs are messy, bad and unmaintainable — is that
so? That was also one of the reasons I started this project: I wanted to see how bad the code AI
can actually write, and whether it can write code that is not great, but at least average.

No reason. Like it, go; don't like it, then keep riding the train. I'm not talking about software,
I'm talking about people.

(P.S.: this paragraph was written during an outbreak of chuunibyou madness. Since it is quite funny,
it is kept here for your amusement.)

---

## 1. Quick Start

```bash
# 1) Start the interactive interface
python3 main.py
#    equivalent: python3 -m ncm_player
#    after install: sharkwave

# 2) Show all options
python3 main.py --help

# 3) Offline self-test (no network needed: crypto / NCM decryption / cover embedding / text layout / lyrics / adaptive layout / QR code / key parsing / option parsing)
python3 main.py --selftest

# 4) Script / pipe mode
echo "search 海阔天空" | python3 main.py --plain
python3 main.py -c "search 海阔天空" -c "play 1" --plain

# 4.5) Windows: force startup under conhost (the legacy console host) — by default startup is refused, see the note at the top
python main.py --conhost

# 5) Select the interface language explicitly (by default it follows the terminal locale)
python3 main.py --lang en
python3 main.py --lang zh_TW
python3 main.py --list-languages     # list every available language

# 6) Download the current song / a playlist / an album (saved to download/ under the user data directory by default)
python3 main.py -c "search 海阔天空" -c "play 1" -c "download" --plain
python3 main.py -c "download pl 123456789" --plain
python3 main.py -c "download al 260499608 -l -q lossless" --plain
```

### Playback backends

| Backend | Capabilities | Supported platforms | Notes |
| ---- | ---- | ---- | ---- |
| `mpv` | pause / seek / volume / exact progress | Linux / macOS | **Recommended** — controlled precisely through its IPC socket |
| `ffmpeg` | pause / seek / volume (volume applies on restart) | Linux / macOS / Windows | The ffmpeg family: uses `ffplay` when available, `ffmpeg` otherwise |
| `mpg123` | pause / seek | Linux / macOS | Lightweight fallback |
| `sim`  | everything | all platforms | Simulated playback: for environments without audio hardware and for the test suite |

> **Platform support**: `mpv` and `mpg123` target Linux / macOS only; the ffmpeg family works on all
> three. When a backend is selected, the player reports the platforms it supports. This is a
> **static** note and does not probe the current system: on Windows it is immediately clear that
> mpv is not applicable, with no need to wait for a failed probe.
>
> `mpv` is controlled through a JSON IPC channel: an AF_UNIX socket file on Unix and a named pipe
> (`\\.\pipe\...`) on Windows — two different IPC mechanisms, so **mpv is not supported on Windows
> at present**. The fallback path lands on `ffplay`, which uses SDL and produces audio on Windows.
>
> **`ffmpeg` family differences across platforms**: `ffplay` bundles SDL and produces audio on all
> three platforms; the fallback path that plays with plain `ffmpeg` when `ffplay` is missing must
> probe for an audio output device, and that probe currently **targets Linux only**
> (`alsa` → `pulse` → `null`). On Windows that fallback path degrades to `null` (silence);
> the `ffplay` path is unaffected.

> Automatic fallback: ① when direct playback of a stream URL fails, the track is **downloaded to a local cache and played from there** (this also works around expired URLs, CDN UA rejection, and ffmpeg crashes on some network streams); ② repeated backend failures switch to the next backend.
> The cache directory `cache/` (inside the config directory) keeps the 30 most recent tracks.

```bash
python3 main.py --backend mpv      # choose a backend at startup (this run only)
backend ffmpeg                             # switch inside the interface (saved to the config)
backend auto                               # auto detection (default)
```

Auto-detection follows a fixed fallback path — **mpv → ffmpeg → mpg123 → sim**: every candidate
undergoes a **capability probe** (playing a short silent WAV), and the first backend that produces
audio is selected. The active backend is shown in the startup interface. If an explicitly requested
backend is unavailable, the player reports the reason and falls back to auto-detection instead of
silently switching to simulated playback. For `mpv`, the system audio output is tried first, with a
fallback to `--ao=null` when no audio device exists (so it also runs in containers).

### Pre-built executables

If you prefer not to install Python, download a pre-built binary (**no Python required**):

| Platform | File | Form |
| ---- | ---- | ---- |
| Linux x86_64 | `sharkwave-linux-x86_64` | single file, ~10 MB |
| macOS (Apple Silicon) | `sharkwave-macos-arm64` | single file, ~10 MB |
| macOS (Intel) | `sharkwave-macos-x86_64` | single file, ~10 MB |

Download from the [Releases](https://github.com/chbilixxq/SharkWave/releases) page. The three Unix
assets are **single executable files**; make the file executable and run it:

```bash
chmod +x sharkwave-linux-x86_64
./sharkwave-linux-x86_64
```

> **No pre-built Windows binary is published as of v1.0.4**: 
> **Running from source on Windows
> is unaffected** and offers exactly the same features:
>
> ```bash
> git clone https://github.com/chbilixxq/SharkWave.git
> cd SharkWave
> python main.py
> ```
>
> The Windows notes below apply to running from source as well (and to the pre-built package once
> it comes back):
>
> **Why the Windows build ships as a zip rather than a single exe**: the Windows build uses
> **one-directory mode**. A single-file build extracts the entire bundle into `%TEMP%\_MEIxxxxxx`
> on every run; because that directory name differs each time, Windows Defender cannot cache scan
> results and must rescan everything. Self-extraction to a temporary directory is also a primary
> trigger for antivirus heuristics, so an unsigned single-file binary is significantly more likely
> to be flagged as `Trojan:Win32/Wacatac` than a one-directory build. One-directory mode additionally
> avoids appending the installer as a PE custom section, so the Windows build does not require binutils.
>
> **Output encoding**: the program normalizes stdout and stderr to UTF-8 at startup, so redirection
> to a file or pipe never fails due to encoding errors, matching the behaviour on Linux and macOS.
>
> **You must run the program inside Windows Terminal on Windows**: this is a **redrawing TUI**
> (alternate screen, cursor positioning, box-drawing borders, East Asian wide characters), and
> rendering it under **conhost** (the legacy console host behind `cmd.exe` / classic PowerShell)
> causes a lot of trouble — imprecise cursor positioning, misaligned wide characters, a different
> alternate-screen behaviour, inconsistent scrolling regions.
> The program therefore **refuses to start** when it detects conhost, and asks you to install
> Windows Terminal (<https://aka.ms/terminal>).
> If you really want conhost, add `--conhost` to force startup — a prominent warning is shown
> first, and **no support is provided for any error you hit under conhost**.
> The detection only looks at environment variables (`WT_SESSION` / `TERM_PROGRAM` and friends),
> so mintty (Git Bash) and the VS Code integrated terminal are not affected.
>
> **Windows language and layout**: the interface language is detected from the Windows system
> locale automatically (Simplified Chinese / Traditional Chinese / English), so setting `LANG` in
> `cmd.exe` or PowerShell is unnecessary. Box-drawing characters and progress bars are sized
> according to the console code page, so list and lyric panes remain aligned on CJK consoles and
> the right border stays within the visible area. If the terminal is configured unusually,
> `NCM_AMBIGUOUS_WIDTH=1|2` sets the column width of ambiguous-width characters explicitly.

> **Linux minimum requirements**: glibc 2.35 or newer (Ubuntu 22.04 / Debian 12 /
> Fedora 39 and later). The Linux binary is compiled for the x86-64 **baseline** ISA
> — no AVX2 / BMI2 / FMA — so machines from around 2013 and earlier are also supported.
>
> If it **prints nothing and exits immediately with code 132**, the CPU does not support the
> earlier build you downloaded — obtain the latest release, or run from source instead.

> On macOS the first run may report "cannot be verified"; open *System Settings → Privacy & Security*
> and choose *Open Anyway*. This is a standard prompt for unsigned binaries and is not a defect in the program.
>
> The executables do **not** bundle `mpv` / `ffmpeg`; audio output still requires these to be installed.

You can also build it yourself (Python 3.9+):

```bash
python3 tools/build_exe.py              # current platform, output in dist/
python3 tools/build_exe.py --onedir     # one-directory build, faster startup
```

GitHub Actions performs the build (see `.github/workflows/release.yml`):

| Trigger | Behaviour |
| ------- | --------- |
| Push a `v*` tag (e.g. `v1.0.3`) | Builds, then publishes to Releases with full release notes |
| Manual trigger (Actions page) | Build only, with an optional UPX compression switch |
| Pull request | Builds and runs the smoke tests to confirm CI is intact |

Builds run on the Actions page, and the binaries produced by a run can be downloaded
directly from that run's page.

**About binary size**: approximately nine-tenths of the ~10 MB is the **CPython interpreter
itself** (libpython is about 240 MB before stripping); the application code accounts for only
~600 KB. The effective reduction levers are therefore `--strip` (remove the symbol table)
and `--optimize 2` (remove docstrings and asserts); together they reduce 68 MB to 9.8 MB.
Excluding unused standard-library modules saves only a few dozen KB more. Further reduction
is possible with UPX (another 20–30 %, via `--upx-dir`), at the cost of false positives from
some antivirus products.

---

## 2. Command Overview

Type `help` inside the interface for a command overview; type `help <command>` for the **detailed help**
(usage, parameters, notes, examples, caveats, related commands). Tab completion, up/down history and PgUp/PgDn output scrolling are supported
(in the browse view `↑`/`↓` scroll by one line instead; **in the comment view `↑`/`↓` move between
entries**; recall a history command with `Ctrl-P` / `Ctrl-N`).

### Playback control
| Command | Description |
| ---- | ---- |
| `search <keyword> [-t <type>] [-p <page>]` | Search, alias `s`. **Songs by default**; the type is given with `-t` |
| `play <index｜all｜song ID｜keyword>` | Play; without arguments it resumes the current track |
| `pause` / `next` / `prev` / `stop` | Pause·resume / next track / previous track / stop |
| `seek <+sec｜-sec｜sec｜mm:ss｜percent>` | Seek within the track |
| `vol <0-100｜+N｜-N>` | Adjust the volume |
| `mode <list｜one｜seq｜shuffle>` | Repeat all / repeat one / sequential / shuffle |
| `list` | Show **every song** in the play queue (▶ marks the current track; switches to full-screen browsing when the list is longer than the window) |
| `list clear` | Clear the play queue and stop playback |
| `retry` | Reload the current track (new source / new quality) |

#### Search types

`search` searches songs only unless another type is specified explicitly:

| Syntax | Result |
| ---- | ---- |
| `search 周杰伦` | Songs (default) |
| `search 周杰伦 -t artist` | Artists (`-t` / `--type`) |
| `search 稻香 -t album` | Albums |
| `search 纯音乐 -t playlist` | Playlists |
| `search 周杰伦 -t lyric` | Songs matched by lyric text |
| `search 周杰伦 --artist` | Shortcut switch, equivalent to `-t artist` |
| `search 周杰伦 -t artist -p 2` | Select a page (`-p` / `--page`) |

> Allowed values: `song` (default) / `artist` / `album` / `playlist` / `lyric`;
> `-t` also accepts the Chinese words (单曲 / 歌手 / 专辑 / 歌单 / 歌词).
> Numbers and type words inside the keyword are **never** interpreted as options — `search 50`, `search 歌手` and `search 1989` are all treated as keywords.

> **Load more with `l`** (the same gesture as on the comment page): after a search, press `l` and the next
> page is **appended** to the current list — the numbering stays continuous, so `play <index>` also reaches
> the newly loaded tracks. To jump straight to page N, use `search <keyword> -p <page>`.

Subsequent operations on results: songs → `play <index>`, artists → `artist <index>`, albums → `album <index>`, playlists → `pl <index>`.

### Download
| Command | Description |
| ---- | ---- |
| `download` (`dl`) | **Download the currently playing song** into the download directory (existing files are skipped) |
| `download <index>` | Download the Nth song of the current search results / playlist / play queue |
| `download <song ID>` / `download <keyword>` | Download a single song by ID / keyword |
| `download all` | **Download every song in the current playlist / search results / play queue** |
| `download pl <index｜playlist ID>` | Open a playlist and download all of its songs |
| `download al <index｜album ID>` | Open an album and download all of its songs |
| `download dir [path]` | Show / change the download directory; `download dir default` restores the default |
| `-q, --quality <quality>` | Quality for this download (defaults to the `quality` setting) |
| `-l, --lyric` | Also download the lyrics (off by default) |
| `--no-cover` | Do not download the cover art (downloaded by default) |

> Options may appear before or after the target, e.g. `download all -q lossless`, `download -l 3`.

#### Cover art

The cover is **downloaded by default** and embedded into the audio file whenever the format allows it:

| Audio format | Cover handling |
| ---- | ---- |
| `mp3` | Written as an ID3v2 `APIC` frame (existing tags keep their other frames) |
| `flac` | Written as a `METADATA_BLOCK_PICTURE` block (type=6) |
| `m4a` / `aac` / `ogg` / `wav` | Embedding is not supported, so a sidecar `.jpg` with the same name is written instead |

Album art from the API is preferred; when unavailable, the cover embedded in the NCM container is
used as a fallback. Cover acquisition failures produce only a warning and do not affect the song download.

#### Lyrics

Lyrics are downloaded only with `-l` (or `--lyric`); they are **off by default**. Lyric files are written alongside the audio:

| File | Contents |
| ---- | ---- |
| `<name>.lrc` | Original lyrics |
| `<name>.trans.lrc` | Translation (generated when the server provides one) |
| `<name>.rom.lrc` | Romanisation (generated when the server provides one) |

#### Quality

`-q` accepts exactly the same values as the `quality` command: `lower` / `standard` / `higher` / `exhigh` (default) / `hires` / `lossless`.
Without `-q` the preference set with `quality` is used. Quality is only a preference — the server decides what your account may actually receive, and the player falls back step by step when a tier is unavailable.

#### Directory layout for playlists and albums

When downloading a playlist or an album, every song is saved to a `download/<playlist-or-album name>/` subdirectory,
and the **playlist / album cover** is stored there as `.jpg` / `.png`:

```
download/
├── 周杰伦 - 晴天.mp3            # a single song: stored flat
├── 周杰伦 - 晴天.jpg            # sidecar cover for formats without embedding
├── 周杰伦 - 晴天.lrc            # lyrics with -l
└── 我喜欢的音乐/                 # playlists / albums: their own subdirectory
    ├── 我喜欢的音乐.jpg          # playlist / album cover
    ├── 周杰伦 - 晴天.mp3
    └── 周杰伦 - 七里香.flac
```

Subdirectory names are sanitised for **both NTFS and ext4**: `/ \ : * ? " < > |` and control characters are removed,
reserved device names (`CON` / `PRN` / `AUX` / `NUL` / `COM1-9` / `LPT1-9`) are avoided, and the length is truncated by bytes (≤200 bytes).

> Downloads are saved to **`download/` under the user data directory** by default
> (`~/.local/share/sharkwave/download`), with file names like `Artist - Title.mp3`.
> If the server returns NetEase's proprietary **NCM encrypted container**, the player decrypts it
> before writing and outputs the actual format as `.mp3` / `.flac`; lossless tracks remain FLAC
> and are never re-encoded.

### Discovering music
| Command | Description |
| ---- | ---- |
| `top [index]` | The chart list / open a chart directly |
| `pl <index｜playlist ID> [play]` | Open a playlist (results of `top` / `rec` / `mine` may be referenced by index) |
| `artist <index｜artist ID>`, `album <index｜album ID>` | An artist's popular songs / an album's tracks |
| `daily [pl]` | Daily recommended songs (default) or recommended playlists |
| `fm` (`fm trash`) | Private FM (`trash` drops the current track) |
| `rec` | Recommended playlists |
| `mine`, `likes` | My playlists / My favourite music (login required) |
| `add [index｜song ID]` | **Add a song from the current list to a playlist** (login required); **without an argument the song being played is used** |

#### add: adding a song to a playlist

`add` first selects the song by index (or song ID), then lists all playlists.
**This step does not return to the main screen**; type the playlist number on the input line to complete the operation:

```text
search 海阔天空     # the current list becomes the search results; 《海阔天空》 is the first entry
add 1               # select the 1st song and list "my playlists"
                    # ↓ the input line shows "Playlist number:"
1                   # 1 = the 1st playlist in the list (named "Old Songs")
✓ Added "海阔天空" to playlist "Old Songs", 12 tracks now
```

```text
play 1              # "海阔天空" is playing
add                 # no argument → the song currently playing is selected
```

| Convention | Meaning |
| ---- | ---- |
| `<index>` | The Nth song of the current list (`search` / `pl` / `likes` / …) |
| `<song ID>` | A plain number greater than 100000, added directly by NetEase song ID |
| omitted | **The song that is currently playing is used** (when nothing is playing the player says so) |
| Input | A playlist number matching the order of the `mine` list; an empty input or Esc cancels |

* Login is required, and only playlists **you created** can be modified.
* A duplicate is reported when the song is already in the playlist; an explicit message is also shown when the song is no longer available.

### Lyrics and information
| Command | Description |
| ---- | ---- |
| `info` | Details of the current song (name / artist / album / duration / release date / bpm / genre / play count) |
| `info --all` | Everything: besides the above, the language / recommended tags / first listen / song ID / MV / backend / volume / mode / progress / copyright |
| `lyric` | Print the lyric context around the current line |
| `lyric on/off` `lyric trans` `lyric roman` | Toggle translation / Romanisation |
| `lyric offset <±sec>` | Adjust the lyric timeline |
| `comment` (`cm`) | **Full-screen comment page**: browse all comments (recommended order), press `v` to like, `s` to expand replies, `i` to reply, `c` to post a new comment (login required) |

> To store lyrics locally, use `download -l`, not `lyric`.

### Account
| Command | Description |
| ---- | ---- |
| `login qr` | **QR-code login**: opens a **full-screen QR view** (it occupies the entire screen and is never truncated by the output pane); pressing `q` returns while polling continues in the background, and running `login qr` again reopens it; when the terminal is too small or colour is disabled, a login link is printed instead |
| `login pass <phone>` | Phone-number login (password input is masked; the entire command line is excluded from history) |
| `login email <email>` | E-mail login (same: a command line carrying the address is excluded from history) |
| `login sms <phone> [code]` | **In-app SMS code login**: if no code is supplied, one is sent first; the code is then entered inside the player (international numbers such as `+852` are supported) |
| `login cookie <MUSIC_U>` | Import a **session cookie from the browser** (copy `MUSIC_U` via developer tools; the full string can be pasted) to log the player in |
| `me` / `logout` | Account information / sign out |

> **Neither credentials nor personal details are written to history.** Commands such as
> `login cookie` are never written to disk at all, and masked input is not echoed.
> In a script, use the environment variable `NCM_MUSIC_U='...'` or feed the
> credential in with `login cookie -`; neither writes to the shell history file.
>
> Phone numbers, e-mail addresses and SMS codes are treated the same way: a command
> line that carries them (e.g. `login pass 13800138000`) is never written to
> `history.txt`, and plain-text records left by older versions are cleaned up
> automatically after upgrading. Without arguments (`login pass`, `login sms`)
> the line contains nothing personal, so it is recorded normally.
>
> **A network failure is not an invalid credential**: when `login cookie` cannot
> reach the server the player reports a **network error** and tells you that
> **re-logging in is not necessary** — only a server that actually answers
> "invalid credential" requires a new login. A network hiccup during QR-code
> login makes the player **keep polling** instead of reporting "QR login aborted".

### Interface and miscellaneous
`clear`, `view`, `theme [name]` (list / switch themes, see §3.1), `backend auto|mpv|ffmpeg|mpg123|sim`,
`provider [name]` (show / switch music provider), `quality lower|standard|higher|exhigh|hires|lossless`,
`about`, `quit`

> The **last line of `about` is the copyright notice, printed in red**.
> Right below the one-line description there is a **New Year greeting**,
> which follows the UI language.

### Command syntax conventions

Every command follows the same rules to avoid ambiguity:

| Convention | Meaning |
| ---- | ---- |
| `<required>` | Angle brackets mark a required argument |
| `[optional]` | Square brackets mark an optional argument |
| `a｜b｜c` | A vertical bar separates mutually exclusive choices |
| `-x <value>` / `--long <value>` | Options taking a value; both spellings are equivalent, and `--long=<value>` also works |
| `-x` | A switch that takes no value |
| `<index>` | The Nth item of the current list, counting from 1 |
| `<xxxID>` | A plain number greater than 100000, requested directly by NetEase ID |

Validation is uniform as well:

* passing arguments to a command that takes none prints "this command takes no arguments" together with its usage;
* an invalid subcommand or enum value prints "unknown xxx: <value>" and lists the allowed values;
* a command that needs an argument prints its usage and an example when it is missing.

> Running `help` alone shows only a compact command overview; use `help <command>` for details.
> Aliases also work — `help dl` is the same as `help download`.

---

## 3. Interface Details

* **Adaptive layout**: at ≥96 columns the left side shows "now playing + queue" and the right side the lyrics;
  between 64 and 95 columns the panels are stacked; narrower terminals degrade to a two-line status plus a lyric line. Panels are compressed automatically when the height is insufficient.
  Terminal size is detected using both SIGWINCH and a per-frame ioctl poll, so resizing also works in
  terminal multiplexers and containers that do not deliver SIGWINCH.
* **Output buffering and paging**: list-style commands (`list` / `search` / `likes` / `top` / `pl` / `daily` / …)
  always print **every entry**; when the output exceeds the window height the player **switches to full-screen browsing**
  and positions itself at the start of that output — `j/k` scrolls by line, `↑`/`↓` **also scroll by one line**,
  `PgUp/PgDn/Space` pages, `g/G` jumps to the ends,
  `q` returns. Browsing can also be entered manually at any time with `PgUp` / `Ctrl-B` (or the `view` command);
  `Ctrl-L` redraws. **Recalling a history command is done with `Ctrl-P` / `Ctrl-N`** (also inside the browser).
* **Shortcuts**: `↑↓` history, `Tab` completion, `Ctrl-A/E` start/end of line, `Ctrl-U` clear the line,
  `Ctrl-W` delete a word, `Ctrl-C` clear the input, `Ctrl-D` quit, `quit/exit/q` quit.
* **Shortcut bar**: the bottom of the main screen carries a line listing
  `Ctrl-S` search · `Ctrl-Space` play / pause · `F3` previous · `F4` next ·
  `+` / `-` volume (**only when the input line is empty**).
  The bottom of the main screen is therefore **two lines**: the command line (second from the bottom)
  plus the shortcut bar (last line); the cursor still sits on the command line.
* **The shortcut bar disappears entirely when it does not fit**: when the terminal is too narrow for the
  **whole** bar, the bar is **not drawn at all** (never half-cut, never a blank line), the command line
  becomes the **last line**, and the freed row goes **back to the output / live area** (the total row
  count does not change). The width is measured in the **actual display width of the current language**
  (the full bar needs **79 columns** in Chinese, **76** in English) and is **recomputed every frame**,
  so it follows terminal resizes.
* **Narrow terminals**: when the key-hint line of a full-screen view is too long it is **folded whole
  segments by priority** (not hard-cut on the right) — "how to quit" always stays visible.
* **Wide characters**: CJK text is counted as 2 columns, so tables, progress bars and panel borders stay aligned in mixed Chinese/English output.
* **In-place selection**: after `add` lists the playlists it **does not return to the main screen** — the input line changes to
  "Playlist number:"; confirming returns to the main screen. An empty input or `Esc` cancels.

### 3.1 Themes

A theme is a **JSON file** living in `ncm_player/theme/` next to the program —
**that directory is the single source of the theme list**, so dropping a valid JSON file in is
enough; no code has to be touched.

```bash
theme                  # list the current theme and every available theme
theme mono             # switch to the monochrome theme (nothing is coloured)
theme amethyst         # switch to any of the built-in themes
```

**11 themes** ship with the player:

| id | Description |
| --- | --- |
| `color` | The default theme. Follows the terminal's own palette and looks exactly like the old build |
| `mono` | Monochrome (nothing is coloured) — good for accessibility and for redirecting to a file |
| `amethyst` 💎 / `ember` 🔥 / `foundry` ⚙ / `hearth` 🕯 / `marlin` 🐟 / `nebula` 🌌 / `slate` 🪨 / `solar` 🌅 | Dark themes |
| `sorbet` 🍧 | A **light** theme — the terminal background has to be light as well |

**A broken theme never keeps the program from starting**:

* a corrupted theme file is **skipped** — the other themes stay usable
  (the error is shown by the `theme` command);
* the theme you selected is missing or corrupted → the player **falls back to the monochrome
  theme** and prints one warning line;
* even if the whole directory is broken, the code still carries a **basic monochrome theme**
  as the last line of defence.

Further notes:

* the environment variable `NO_COLOR` and the startup flag `--mono` **disable colours entirely**;
* colours may be written as `#RRGGBB` (true colour) / `#RGB` / `ansi:N` (one of the 16 ANSI
  slots) / `none`; on a terminal without true-colour support a theme is **degraded to the
  nearest ANSI slot** according to its own `palette`;
* the interface code only names **semantic roles** (`error` / `muted` / `border` / `success` …)
  and the theme file decides which colour each role gets — so **making your own theme
  requires no Python code at all**;
* the file format, the role table and a validation checklist are documented in
  `ncm_player/theme/THEME_DEV.md`;
* the pre-built binaries (single-file programs for Linux / macOS) **bundle all themes**, so the
  theme directory does not have to be copied alongside them.

---

## 4. Configuration and Data

The configuration directory is created automatically, in this order of preference:

1. `$NCM_CONFIG_DIR` (explicit override)
2. `$XDG_CONFIG_HOME/ncm-player`
3. `%APPDATA%\ncm-player` (Windows convention, roaming profile)
4. `~/.config/ncm-player`
5. `.ncm-player` next to the program (portable mode)

> The candidate chain **does not include a temporary directory**: when the system cleans up
> temporary directories, the configuration, cookies and device identifier are lost together,
> manifesting as an unexpected logout and lost settings. If none of the candidates is writable,
> the program fails with an explicit error and suggests setting `NCM_CONFIG_DIR`, rather than
> silently relocating.

| File | Contents |
| ---- | ---- |
| `config.json` | Quality / volume / play mode / theme / backend preference / download directory |
| `cookies.txt` | Login credentials (Netscape cookie format — **never share these**) |
| `device.json` | Device identifier (needed by the emulated client) |
| `history.txt` | Command history |

> The package name `ncm_player`, the config directory `ncm-player` and the `NCM_*`
> environment variables date from the project's early days and are kept as an internal
> codename; they are unrelated to the display name SharkWave and will not be renamed.

The download directory defaults to **`download/` under the user data directory**
(Linux / macOS: `~/.local/share/sharkwave/download`, with `XDG_DATA_HOME` overriding the base;
Windows: `%LOCALAPPDATA%\sharkwave\download`) and can be
changed with `download dir <path>` (stored as `download_dir` in `config.json`; the directory
is listed in `.gitignore`). The program directory may be read-only, and in a single-file
build it is a temporary extraction directory, so storing downloads there is not reliable.

Environment variables: `NCM_CONFIG_DIR` (override the configuration directory; useful for portable deployments and test isolation),
`NO_COLOR` (disable colour), `COLUMNS`/`LINES` (layout in pipe mode),
`NCM_DEBUG` (print stack traces on command errors and resize debug output),
`NCM_LANG` (force the interface language, equivalent to `--lang`),
`NCM_MUSIC_U` (login credential — read from here it **never** enters the shell history),
`NCM_CRYPTO_BACKEND` (crypto backend: `auto` / `python` / `cryptography` / `pycryptodome`),
`NCM_DECRYPT_MODE` (where NCM decryption runs: `auto` / `process` / `inline`),
`NCM_DECRYPT_MIN_BYTES` (minimum file size that triggers decryption in a subprocess, 8 MB by default),
`NCM_I18N_STRICT` (set to `1` to warn about message keys that cannot be found at runtime),
`NCM_AMBIGUOUS_WIDTH` (render East_Asian_Width=A characters as `1` or `2` columns; on Windows the default is auto-detected from the console code page).

---

### Data storage paths per platform

| Purpose | Linux / macOS | Windows |
| ---- | ---- | ---- |
| Configuration directory | `~/.config/ncm-player` (override with `XDG_CONFIG_HOME`) | `%APPDATA%\ncm-player` (roaming) |
| User data directory | `~/.local/share/sharkwave` (override with `XDG_DATA_HOME`) | `%LOCALAPPDATA%\sharkwave` (local) |
| Download directory | `<user data directory>/download` | `<user data directory>\download` |
| Playback cache | `<config directory>/cache` | `<config directory>\cache` |
| Configuration files | `config.json` / `cookies.txt` / `device.json` / `history.txt` | same |

> On Windows `%APPDATA%` is usually `C:\Users\<name>\AppData\Roaming` and `%LOCALAPPDATA%`
> is `C:\Users\<name>\AppData\Local`. The configuration lives in the roaming profile (it
> follows you to another machine); the data lives on the local disk (large files do not roam).
>
> All three environment variables override the defaults: `NCM_CONFIG_DIR` sets the
> configuration directory, `XDG_CONFIG_HOME` / `XDG_DATA_HOME` set the XDG-style roots.
> `NCM_CONFIG_DIR` always takes precedence, on every platform.

## 4.1 Interface Language

At startup the player reads the terminal's locale environment variables to decide the interface language, in decreasing priority:
`--lang` → `NCM_LANG` → `LC_ALL` → `LC_MESSAGES` → `LANG` → `LANGUAGE`.

`cmd.exe` and PowerShell do not set those variables by default, so on Windows the player asks the
system for the user's default locale (`GetUserDefaultLocaleName`) and falls back to the ANSI code
page — normally, setting `LANG` manually on Windows is **not** required.

| locale | Language |
| ------ | ---- |
| `zh_CN` / `zh_SG` | 简体中文 |
| `zh_TW` / `zh_HK` / `zh-Hant-*` | 繁體中文 |
| `en` / `en_*` | English |
| anything else | falls back to English |

A language can also be forced with `--lang` or the `NCM_LANG` environment variable:

```bash
python3 main.py --lang en
python3 main.py --lang zh_TW
python3 main.py --lang zh_CN.UTF-8      # a locale with an encoding suffix works too
NCM_LANG=en python3 main.py --plain -c "help download"
```

List every available language (then exit — useful for scripts):

```bash
python3 main.py --list-languages
```

```
Available languages:
  en     English  (en / en_US / en_GB)
  zh_CN  简体中文  (zh_CN / zh_CN.UTF-8)
  zh_TW  繁體中文  (zh_TW / zh_TW.UTF-8)
  zh_HK  繁體中文（香港）  (zh_HK / zh_HK.UTF-8)
```

When `--lang` names a language that is **not implemented**, the player does not fall back silently — it explains
the situation on stderr and lists the available languages:

```
Language not implemented, falling back to English: ja
Available languages:
  ...
```

The implementation lives in `ncm_player/i18n.py` and `ncm_player/locale/`:

* Languages are **registered explicitly** through `LOCALE_TO_LANG` and `CATALOG_MODULE`;
  there is no hard-coded 「Chinese, otherwise English」 branch — an unrecognised locale
  always falls back to `DEFAULT_LANG` (English).
* A message key *is* the Simplified Chinese source string, so Simplified Chinese needs no catalogue;
  every other language has its own `locale/<language>.py` (`en.py`, `zh_TW.py`).
* Lookup order: the current language catalogue → the default language (English) catalogue → the key itself,
  so untranslated entries automatically display English when a new language is added.
* Adding a language requires three steps: register it in `i18n.LANGUAGES` / `LOCALE_TO_LANG` / `CATALOG_MODULE`,
  then provide a `locale/<language>.py`.
* Command aliases are **language-independent lowercase literals**: Chinese aliases (`下载`, `播放列表`,
  `排行榜` …) work in every interface language, and English aliases (`dl`, `playlist`, `charts`,
  `browse` …) are fixed as well — they are never translated or lost when the language changes.

---

## 5. FAQ

**No audio output**: check the playback backend reported at startup, and install any one of the following:

```bash
sudo apt install mpv        # recommended
sudo apt install ffmpeg     # provides ffplay
sudo apt install mpg123
```

**Incorrect interface language on Windows (always English)**: current builds read the Windows
system locale directly (no `LANG` / `LC_ALL` required); a Simplified Chinese system shows Simplified
Chinese and a Traditional Chinese system shows Traditional Chinese. If the language is still
incorrect, check the preferred language under *Settings → Time & language → Language & region*,
or force it with `--lang zh_CN` / `NCM_LANG=zh_CN`.

**List or lyrics pane misaligned on Windows / lyrics border disappears**: the cause is CJK consoles
rendering box-drawing characters (`│─╭`), the progress bar (`█`) and other East_Asian_Width=A
characters in **two columns**. Current builds adapt automatically to the console code page. If
`experimental.rendering.forceAmbiguousWidth` is enabled in Windows Terminal, set
`NCM_AMBIGUOUS_WIDTH=2` (or `1`) to specify the character width explicitly.

**"Cannot play / no rights / VIP-only"**: some songs are restricted by copyright or membership.
Use `quality standard` to drop to 128k and then `retry`; if it still fails, the account or region
does not have playback rights for the track.

**The progress bar stops at 30 seconds**: the track is a **VIP preview** for the current account
(the API returns only a 30-second excerpt); the player displays the actual audible length. Log in
with a subscription to play the full track (`login qr`).

**"Direct playback failed, downloading locally instead"**: this is the normal fallback — the audio
is fetched into the cache directory and played from there. The log shows
`使用本地缓存播放：xxxx.mp3`.

**What format do downloads have — are they encrypted NCM files?** Ordinary download endpoints
return mp3 / flac directly. If the server returns an NCM encrypted container, the player recognises
the `CTENFDAM` header, decrypts it with the built-in pure-standard-library AES-128-ECB, and saves it
with the actual audio format as `.mp3` / `.flac` (lossless tracks are not re-encoded). The download
directory therefore contains only directly playable files; no `.ncm` containers remain.
Use `download dir` to show the directory and `download dir <path>` to change it.

**Slow downloads / downloading a complete playlist**: `download` runs as a background task and does
not block playback or the interface (in script mode it waits for the download to finish before
exiting). Open a playlist with `pl <index>` and then run `download all`, or go straight to
`download pl <playlist ID>`; for albums, use `album <index>` followed by `download all`, or
`download al <album ID>`. Songs that were already downloaded are skipped.

**Why the cover was not embedded in the audio file**: only `mp3` (ID3v2 `APIC`) and `flac`
(`METADATA_BLOCK_PICTURE`) support embedded covers. `m4a` / `aac` / `ogg` / `wav` do not, so a
sidecar `.jpg` with the same name is written next to the audio instead. When the song has no cover
art at all, a warning is printed and the audio file is still saved. Pass `--no-cover` to disable
cover downloads.

**Storing lyrics locally**: use `download -l` (or `--lyric`); lyrics are not downloaded by default.
This produces `<name>.lrc`, plus `<name>.trans.lrc` and `<name>.rom.lrc` when a translation or
Romanisation exists. The `lyric` command only displays lyrics — it never writes files.

**Using a different quality for a single download**: use `download -q <quality>`; the values are
identical to the `quality` command. Without `-q` the preference set with `quality` is used.

**Why a downloaded playlist / album is placed in a subdirectory**: playlists and albums are saved
to `download/<playlist-or-album name>/`, and the playlist / album cover is stored there too.
Directory names are sanitised for NTFS and ext4 (illegal characters removed, reserved names such as
`CON` / `PRN` / `COM1` avoided, length limited). Single songs — by index, song ID or keyword — are
still stored flat in `download/`.

**Specifying the `search` type argument**: songs are searched by default. To search artists /
albums / playlists / lyrics, use `-t <type>` or the shortcut switches:
`search 周杰伦 -t artist`, `search 稻香 --album`, `search 纯音乐 -t playlist -p 2`.
Numbers and type words inside the keyword are never interpreted as options — `search 50` and
`search 歌手` are treated as keywords.

**Difference between `help` and `help <command>`**: `help` displays the compact command overview;
`help <command>` prints the detailed help (aliases, usage, subcommands, parameters, notes, examples,
caveats, related commands). Aliases work here as well.

**API returns "operation too frequent, blocked by risk control"**: bursts of requests are
rate-limited; retry after a short wait. The player already retries with exponential backoff.

**"SSL certificate verification failed" when logging in with the Linux build**: the pre-built binary
carries the `libcrypto` of the build container, which looks for root certificates in a path that is
baked in at compile time and therefore misses on some distributions — not a single root certificate
gets loaded. Since v1.0.4 the program explicitly loads the CA bundle that really exists on the
system (`/etc/ssl/certs/ca-certificates.crt` and other common paths), so usually nothing has to be
done (the v1.0.4 Linux build has been verified to log in normally on a real distribution);
if it still fails, point it at a CA bundle with an environment variable and retry:

```bash
SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt ./sharkwave-linux-x86_64
```

> The program **never** disables certificate or hostname verification — that would hand your login
> credentials to a man-in-the-middle.

**QR login view does not open**: prefer scanning with the NetEase Cloud Music app (the bottom of the
view shows the waiting / scanned / success state live). The QR code is shown together with a link
`https://music.163.com/login?codekey=…`: opening it **on the phone** completes the sign-in;
opening it in a **desktop browser** signs in to the web version (the session stays in the browser),
so to log the player itself in, run `login cookie <MUSIC_U>` to import the browser's credentials.

**Using the comment page**: type `cm` (or `comment`) to open the full-screen comment page:

- `j/k` / `↑` `↓` move **between entries** (a comment, or an expanded reply); the viewport follows;
- `PgUp/PgDn/Space` page **by line**, `g/G` jump to the ends;
- `l` **loads more** — more **replies** when the cursor is inside an expanded thread, otherwise more
  **comments**; `Enter` always loads more comments;
- `s` **expands / collapses** a thread (replies are shown inline under the parent; collapsing and
  re-expanding does not re-request them);
- `v` **likes / unlikes** the current entry (comments and replies both work);
- `i` **replies** to the current entry, `c` posts a **new** comment on the song;
- `r` refreshes (main list plus the expanded replies);
- `q` returns.

Posting and replying require logging in first with `login qr` / `login sms` / `login cookie`,
otherwise a message is shown; `Esc` cancels the input. Comments are listed in **recommended order**
(the v2 endpoint has no separate "hot comments first" field).

**SMS code not received / login rejected**: the usual causes are sending too often or triggering
risk control; retry after a short wait. If the server requires a CAPTCHA (impractical in a
terminal), the message explains this and you can switch to `login qr` or `login cookie`.
Use the form `login sms +852xxxxxxxx` for international numbers.

**Reopening the QR view**: yes. Running `login qr` generates a new QR code and replaces the
outstanding one (the previous polling stops); pressing `q` returns while the scan continues in the
background.

**Terminal too small for the QR code**: the QR code requires about 45 columns × 22 rows; if it does
not fit, the player prints an explicit message and a login link that can be opened directly — enlarge
the terminal and run `login qr` again. The code relies on black and white backgrounds to distinguish
light from dark: with `NO_COLOR=1`, `--mono` or the `mono` theme it cannot be rendered and the login
link is used instead (the message states the reason).

**Leaving the QR view**: press `q` / `Esc` to return to the prompt line while the scan continues in
the background; the result is printed as usual, and a successful scan closes the view and saves the
credentials automatically.

---

## 6. Project Layout and Tests

```
main.py                  # entry point (forwards to ncm_player.cli:main)
ncm_player/              # the whole implementation (standard library only, split by responsibility — see below)
tests/                   # pytest suite (755 checks)
LICENSE                  # the full GPL-3.0 legal text (source code only)
NOTICE                   # per-resource licensing summary (which file falls under which licence)
LICENSES/
  CC-BY-NC-SA-4.0.txt              # licence text for the documentation and preview images
  ICON-NOTICE.txt                  # provenance and usage note for the application icon
  python-qrcode-BSD-3-Clause.txt   # licence copy of the bundled third-party component
icon.png                 # the application icon (AI-generated, see LICENSES/ICON-NOTICE.txt)
about_icon.txt           # the prompt record used to generate the icon
README.md                # the Chinese documentation
README_EN.md             # this document
CHANGELOG.md             # changelog
SECURITY.md              # how to report security issues and credential leaks
pyproject.toml           # project metadata
download/                # legacy default location (now under the user data dir, see section 4; gitignored)
tools/
  backend_test.py        # real playback backend tests (mpv / ffplay, 11 checks each)
  download_test.py       # offline download tests (NCM decryption / cover / lyrics / directories, 28 checks)
  add_test.py            # offline tests for `add` (picking a song / playlist / error codes, 28 checks)
  tui_sim_test.py        # in-process TUI simulation tests (layout / commands / paging / login, 59 assertions)
  tui_test.py            # end-to-end tests driven through a pseudo-terminal (26 checks, needs /dev/ptmx)
  build_exe.py           # package into a single-file executable (PyInstaller, ~10 MB output)
  i18n_check.py          # check the message catalogues against the source (CI blocker)
  check_version.py       # check that the version number has a single source (CI blocker)
  check_commit_msg.py    # check Conventional Commits messages (CI blocker)
  check_isa.py           # verify the build carries no AVX2/BMI2/FMA (pre-release check)
  make_shots.py          # produce terminal screenshots (screenshots/tui-*.html)
  resize_debug.py        # diagnostics: child-process output during a resize
  pty_size_test.py       # diagnostics: PTY size propagation and signal delivery
  ffbin/                 # optional: static ffmpeg (used to verify the ffplay backend locally)
  asoundrc               # optional: ALSA null device configuration for silent environments
.github/
  workflows/
    test.yml             # GitHub Actions: lint + test + consistency + commit message
    release.yml          # GitHub Actions: build executables for three platforms and publish a Release
  ISSUE_TEMPLATE/        # issue templates: bug / feature / config
screenshots/             # project assets: preview-*.png (tui-* are test output, not tracked)
```

### Module breakdown

The dependency direction is strictly bottom-up and there are no circular imports (cross-module type annotations always go through `TYPE_CHECKING`).

| Module | Responsibility |
| ---- | ---- |
| `constants` | Application name / API host / shared request headers / fixed weapi parameters / quality ladder / `APP_ROOT` (version forwarded from `version`) |
| `version` | The **single source** of the version number (`__version__`); `constants` and `pyproject.toml` both read from it |
| `cli` | Command-line argument parsing + `main()` (used by `main.py` and `python -m ncm_player`) |
| `textwidth` | Wide-character width, display-width truncation / padding / centring, time and size formatting, control-character sanitising |
| `theme/` | Theme system: `spec.py` parsing and validation · `core.py` loading and rendering · the `*.json` theme files (**the single source of the theme list**) · `THEME_DEV.md` (authoring guide) |
| `util` | `clamp` / `ensure_dir` / `now_ms` / `safe_json` / configuration-directory resolution / user data directory |
| `crypto` | AES-128-CBC / ECB (T-table implementation), RSA modular exponentiation, weapi encryption + optional C acceleration backend |
| `decryptor` | Process isolation for NCM decryption: files of 64 MB or more are decrypted in a subprocess, keeping the main process's GIL free |
| `security` | Credential protection: sensitive-command detection, history cleanup, masked input, credential parsing |
| `providers/` | Music-provider abstraction: `base` defines the `MusicProvider` interface, `netease` is the NetEase implementation, plus the registry and factory |
| `audio` | NCM (`CTENFDAM`) decryption, audio format detection, file and directory name sanitising, quality fallback ladder |
| `cover` | Image format detection; mp3 ID3v2 `APIC` writing, flac `METADATA_BLOCK_PICTURE` writing |
| `client` | HTTP client: cookie handling + api / weapi channels, risk-control backoff retries |
| `models` | `Song` / `Playlist` / `Artist` / `Album` / `ResultSet` / `LyricSheet` |
| `metacache` | Prefetching + TTL/LRU cache + single-flight for song metadata (so `info` no longer blocks) |
| `backends/` | Playback backends: the `base` abstraction and the `mpv` / `ffplay` / `mpg123` / `sim` implementations; filtered by OS (`mpv` / `mpg123` are Linux / macOS only) |
| `config` | Persistent configuration (`config.json`) |
| `engine/` | Playback engine (split from the former 594-line `engine.py`): `queue` / `lyrics` / `cache` / `backends` / `player` orchestration |
| `ansi` | Width measurement, truncation, padding and wrapping that understand ANSI sequences |
| `render` | Render components: playback panel, lyric panel, progress bar, bordered boxes, adaptive layout |
| `app` | Application core: message buffer, event queue, background tasks, command dispatch |
| `keys` | Raw terminal key-sequence parsing |
| `ui/` | Interface layer: the `terminal` full-screen TUI, the `plain` text mode, and the `prompt` inline input |
| `downloader` | Downloader: writing files, NCM decryption, cover embedding / sidecar files, sidecar lyrics, playlist / album subdirectories |
| `commands/` | Command system: the `registry` plus `playback` / `search` / `discover` / `download` / `info` / `comment` / `account` / `misc` / `help` |
| `qrcode/` | The bundled python-qrcode (`_vendor`) and the terminal QR renderer (`render`) |
| `i18n` | Internationalisation: locale parsing, the language registry, the `t()` entry point |
| `locale/` | Message catalogues: `en.py` (English) and `zh_TW.py` (Traditional Chinese, shared by zh_TW / zh_HK) |
| `selftest` | Offline self-test (16 checks) |

> Commands register themselves in `commands.registry.COMMANDS` / `ALIASES` through the `@command` decorator at import time,
> which is why the entry point `main.py` explicitly does `import ncm_player.commands`.

```bash
python3 -m pytest -v                    # pytest suite (755 checks, runs on every CI build)
python3 main.py --selftest              # offline self-test (16 checks)
python3 tools/i18n_check.py             # message catalogues vs. source (CI blocker)
python3 tools/check_version.py          # single-source version number (CI blocker)
python3 tools/download_test.py          # offline download tests (28 checks)
python3 tools/add_test.py               # offline tests for `add` (28 checks)
python3 tools/tui_sim_test.py           # TUI simulation: layout / commands / paging / login / adding to a playlist (59 checks)
python3 tools/backend_test.py           # real backends: advance / pause / seek / auto-track-change (11 checks)
python3 tools/tui_test.py               # PTY end-to-end: real terminal / paging / resize (26 checks)
python3 tools/make_shots.py             # produce coloured terminal screenshots (screenshots/*.html)
python3 tools/resize_debug.py           # diagnostics: child-process output during a resize
python3 tools/pty_size_test.py          # diagnostics: PTY size propagation and signal delivery
```

Interface previews:

| 64×22 stacked | Full-screen scrollback | `login qr` QR view |
| --- | --- | --- |
| ![](screenshots/preview-narrow.png) | ![](screenshots/preview-browse.png) | ![](screenshots/preview-qr.png) |

(The wide two-column layout is the screenshot at the top of this page.)

Implementation notes:

* **weapi encryption**: a pure-standard-library AES-128-CBC (the S-box is constructed from the finite field and comes with
  NIST test vectors for self-verification) plus RSA modular exponentiation, so encrypted endpoints such as login,
  daily recommendations and private FM can be called directly.
* **Playback engine**: queue / four play modes / URL caching with quality fallback / prefetching of the next track /
  automatic backend switching after repeated failures; the backends sit behind a common abstraction, `mpv` is driven
  through IPC and `ffplay` through SIGSTOP pausing + `-ss`-based restarting + wall-clock progress.
* **Lyrics**: LRC parsing (multiple timestamps, the `offset` tag), merging of translations and Romanisation, and
  scrolling highlight that follows the playback position; with `download -l` the original text / translation /
  Romanisation are written as sidecar `.lrc` / `.trans.lrc` / `.rom.lrc` files.
* **Downloads**: `download` covers the current song / an index / a song ID / a keyword / search results / a playlist / an album;
  it includes a pure-standard-library AES-128-ECB implementation and NCM (`CTENFDAM`) decryption, writes the format implied by
  the real file header (`.mp3` / `.flac` and friends) so the result is directly playable; `-q` selects a one-off quality;
  playlists and albums are saved to a subdirectory of the same name together with their cover; downloads run as background tasks.
* **Cover art**, implemented with the standard library only — for mp3 the ID3v2 tag is parsed and rebuilt with an
  added `APIC` frame (both the v2.3 big-endian frame length and the v2.4 syncsafe variant are handled, existing frames
  are preserved, and rewriting replaces rather than appends); for flac the metadata blocks are parsed and a
  `METADATA_BLOCK_PICTURE` (type=6) is inserted while STREAMINFO stays first.
  Tags flagged with unsynchronisation or an extended header are left untouched and a sidecar file is written instead, so
  the file is never corrupted. Formats without embedding support always get a sidecar image.
* **Directory name sanitising**: playlist and album subdirectory names work on both NTFS and ext4 — illegal and
  control characters are filtered out, reserved device names (`CON` / `PRN` / `AUX` / `NUL` / `COM1-9` / `LPT1-9`) are
  avoided, and the length is truncated by bytes.
* **Adding to a playlist**: `add <index|song ID>` selects the song, lists "my playlists", and lets you type the playlist
  number on the input line to finish (without returning to the main screen). Under the hood it calls
  `/api/playlist/manipulate/tracks` over the weapi channel; `trackIds` must be a JSON array string, and the server
  distinguishes "song already present" / "no permission" / "song delisted" with 502 / 404 / 400.
* **QR codes**: the QR matrix for the QR login is generated by the bundled `python-qrcode` (BSD-3-Clause,
  Copyright (c) 2011, Lincoln Loop) and rendered with the half-block character `▀` plus black and white backgrounds,
  two rows at a time.

---

## 7. License and Disclaimer

### Licensing at a glance

This project is **licensed per resource**: different kinds of files fall under different licences.

| Resource | Scope | Licence | Full text |
| ---- | ---- | ---- | ---- |
| **Source code** | `main.py` / `ncm_player/` / `tools/` | **GPL-3.0** | [LICENSE](LICENSE) |
| **Documentation and previews** | `README*.md` and related files, plus `screenshots/preview-*.png` | **CC BY-NC-SA 4.0** | [LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt) |
| **Application icon** | `icon.png` | see [LICENSES/ICON-NOTICE.txt](LICENSES/ICON-NOTICE.txt) | same |
| **Third-party components** | the bundled `python-qrcode` | BSD-3-Clause | [LICENSES/python-qrcode-BSD-3-Clause.txt](LICENSES/python-qrcode-BSD-3-Clause.txt) |

The `LICENSE` file at the repository root covers **the source code only**.
The documentation, preview images and icon are governed by their own terms —
`LICENSE` is not a blanket licence for the entire repository. See [NOTICE](NOTICE)
for the summary.

> The `tui-*.txt` / `tui-*.html` files under `screenshots/` are test output. They are not
> released as project assets, are not covered by CC BY-NC-SA 4.0, and are not tracked in git.

> **The wheel / PyPI install does not embed the full licence text.** PEP 639's
> `license-files` field requires setuptools ≥ 77, which in turn dropped Python 3.8;
> this project still supports 3.8, and the two are mutually exclusive, so the field
> is not declared. Treat the **`LICENSE` and `LICENSES/` texts in the source
> repository** as authoritative.

### Source code: GPL-3.0

The source code is released under the **GNU General Public License v3.0**.

| Term | Meaning |
| ---- | ---- |
| Allowed | Free use, copying, modification and redistribution, **commercial use included** |
| Allowed | Releasing a derivative under the same terms (GPL-3.0) — **ShareAlike** |
| Required | **Must** ship this repository's `LICENSE` and the copyright notice, and name the original author |
| Not allowed | Integrating the code into a closed-source proprietary product and distributing that product as a whole (using it as a separate library under GPL is fine) |
| Not allowed | Claiming original authorship, or removing the copyright and licence notices |

A suggested attribution (adjust as needed):

> Based on SharkWave.
> Original author: SharkeyWafu, released under the GPL-3.0 licence.

GPL's **copyleft** means a modified version must also be released under GPL-3.0 — it cannot
be closed-sourced. Unlike CC, however, **GPL does not forbid commercial use**: you may sell it
or bundle it into a commercial product, provided your own modifications remain open.

The full legal text is in [LICENSE](LICENSE).

### Documentation and preview images: CC BY-NC-SA 4.0

The documentation in this repository (`README.md` / `README_EN.md` / `CHANGELOG.md` and so on)
and the interface preview images (`preview-*.png`) under `screenshots/`
are released under **CC BY-NC-SA 4.0** (Creative Commons Attribution-NonCommercial-ShareAlike
4.0 International) — the full legal text is in
[LICENSES/CC-BY-NC-SA-4.0.txt](LICENSES/CC-BY-NC-SA-4.0.txt).

| Term | Meaning |
| ---- | ---- |
| Allowed | Free use, copying, modification and redistribution for **non-commercial** purposes such as personal study and research |
| Allowed | Releasing a derivative under the same terms (CC BY-NC-SA 4.0) |
| Not allowed | Any commercial use (selling it, paid courses or services, bundling it into commercial products, …) |
| Not allowed | Releasing a modified version under terms incompatible with the original (especially proprietary or commercial ones) |
| Required | **Attribution** when redistributing: keep the copyright information and name the original author |

> The CC licences are not OSI-approved open-source licences, because they restrict commercial use.

### Application icon

`icon.png` was produced by an AI image generation model (the prompt is recorded in
`about_icon.txt`). It is covered by neither GPL-3.0 nor CC BY-NC-SA 4.0.

* Allowed: use the icon freely to refer to or identify this project, including shipping it
  with a derivative work of this project;
* Not allowed: modifying the icon (cropping, adding text, compositing, …) and then using it
  for another product, service or commercial purpose.

For any other use, contact the author through the GitHub repository page.

### Third-party components

| Component | Licence | Notes |
| ---- | ---- | ---- |
| [python-qrcode](https://github.com/lincolnloop/python-qrcode) | BSD-3-Clause | Only its pure-standard-library part is used to generate the QR login code; the source is bundled in `ncm_player/qrcode/_vendor.py`, the copyright notice is preserved in `_QRCODE_LICENSE`, and a copy is in `LICENSES/python-qrcode-BSD-3-Clause.txt` |

### Disclaimer

* The licences above cover **this project's own code and assets** only; they do not cover NetEase
  Cloud Music's content, trademarks or API authorisation — the copyright of the music remains with
  its rightful owners.
* This project fetches data through NetEase Cloud Music's public web interfaces; please respect
  the NetEase Cloud Music terms of service and do not use it for bulk scraping or in ways that
  violate those terms.
* The project is provided "as is", without any express or implied warranty; any consequences of using it
  (including account risk control, bans and data loss) are borne by the user.
* Login credentials (`cookies.txt` and related files) are confidential account data — never share them or ship them with the code.
* The application icon was AI-generated and may resemble existing artwork or trademarks; users
  should assess its usability themselves.
* Logging in requires pasting your account credential (the `MUSIC_U` cookie); a leaked credential
  is equivalent to a stolen account. See [SECURITY.md](SECURITY.md) for how to report one.

---

> SharkWave Copyright (C) 2026-2027 SharkWave contributors.

> GitHub: https://github.com/chbilixxq
