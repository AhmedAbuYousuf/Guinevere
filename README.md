# Guinevere

A personal assistant desktop app (Python core, web UI in a pywebview window). It opens on **Home**, one text bar;
the modules are Projects (kanban boards), Downloader, Splitter, Share (LocalSend), Extractor (text from images),
Papers and Faceclaims.

## Run it

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

Python 3.11–3.13. The window is a pywebview window that shows the web UI in `val/webui/` using Edge WebView2,
which is built into Windows 10 and 11. `python main.py --debug` opens the web inspector (right-click > Inspect).
`python main.py --classic` still opens the old Tkinter window.

The sidebar's **Tools** list (under Settings) shows a green light for each tool that's up to date and a red one for any that needs attention; click it to open Settings.

On first run open **Settings**, press **Check all**, and install Deno and ffmpeg
(plus a Whisper model from Whisper's **Models** menu if you want transcripts).

## Home
Guinevere opens here: her icon, a greeting with your Windows name, and one text bar. For now it follows a few plain
rules (no ChatGPT needed):
- **Paste a link** (with or without words around it) and press Enter: you stay on Home while Guinevere says
  "Fetching the video…", then the Downloader's usual pop-up opens over Home (the playlist picker for playlists).
  Words like *audio*, *song*, *mp3* or *podcast* start it on *Audio only*. After **Download**, a progress card in the
  conversation follows it, with **Open Downloader** and **Stop**. A link with no video offers **Save this page**.
- **"save this page" + a link** offers the Save page pop-up.
- **"open projects"**, **"show my downloads"**, **"go to settings"**: opens that module. Naming a module without
  "open" offers a button instead.
- Anything else gets a short "here's what I can do" with shortcuts. **New conversation** clears the chat.

## Projects

A projects window with one kanban board per project (it starts with Reading Goals, Software and Personal Goals).

- **New project**: name, description, colour, and how many columns the board starts with (1 to 8), each named.
- **On the board**: click a column's name to rename it; its **…** menu adds a column after it or deletes it
  (its tasks move to the column on the left). **Add column** at the end adds one more (up to 12).
- **Tasks**: **Create task** (or a column's **+**) opens the form: name, description, column, due date, priority,
  tags and attachments (links to files on this PC; drop files on the window while the form is open).
  Click a task to edit or delete it.
- **Moving tasks**: drag a task onto another task to put it just above, or onto a column's empty space to put it
  last. The **‹ ›** buttons move it one column without a mouse.
- Saved automatically to `data/projects/projects.json` (with `projects.json.bak`, refreshed every 10 minutes at most).

## Extractor

Reads the text in photos, scans and screenshots, offline, with Tesseract (over 100 languages).

- **First time:** install Tesseract from Settings > Tools & updates (or the button on the Extractor page). Guinevere
  downloads UB Mannheim's Windows installer and puts it in `data\tools\tesseract`. Windows may ask to allow it.
- **Languages:** "Reads: …" at the top. Tick the languages your images have; each is downloaded once (to
  `data\tools\tessdata`) the first time it's used. "Spot the writing system by itself" turns sideways pages upright
  and tells you when the writing needs a language you haven't ticked.
- **Add images:** click or drop them on the page, or paste one with Ctrl+V. They're read one after another.
- **Open** a result to see what was found (text in wisteria, pictures dashed blue), fix the text, copy it,
  save the pictures (logos, photos, signatures) one by one or as a .zip, and download as:
  **Word**, a form you can fill in: each box of the form is a bordered box you click into and type, each answer
  line is a line you type on, tick boxes are Word tick boxes you can click, printed text stays where it was (and
  editable), pictures stay in place, unsure words are underlined with dots; **Searchable PDF** (the image with selectable text), **Text** or **Markdown**.
  Text edits are used in the Word, Text and Markdown files (if you change the number of lines, the Word file flows
  the text instead of placing it).
- Saved to `downloads\Extractor`. Results are kept in `data\extractor` (the last 40).
- Weaker on handwriting; the Word layout is close to the image but not pixel-perfect.

## Downloader

Paste a link (video, Short, or playlist) → **Look up** → choose → **Download**.

- **Video** at Best / 2160p … 360p, saved as MP4 or MKV. Among equal resolutions MP4/M4A streams are preferred,
  so files play everywhere without re-encoding.
- **Audio only** as MP3, M4A, Opus, or the original stream.
- **Only part of it**: from / to times (`90`, `1:30`, `1:02:03`), cut accurately at those points.
- **YouTube subtitles** (uploaded or auto-generated) in the languages you list (`en`, `en,bn`), saved as .srt
  and optionally put inside the video.
- **Title, thumbnail and chapters** added to the file.
- **Playlists**: whole playlist or only some items (`1-5,8`), saved in a folder named after the playlist.
  One broken video doesn't stop the rest.
- **Transcribe with Whisper** after downloading: writes `<name>.txt` and `<name>.whisper.srt` next to the file.
  Uses an NVIDIA GPU if one is set up, otherwise the CPU.
- **Queue**: downloads run one after another; each row shows progress, speed and time left. Cancel, show the file,
  or see why a download failed.

Your last choices are remembered. Downloads go to the folder set in Settings > Downloads
(default `downloads\` in the project, with a `YouTube` subfolder while "A subfolder for each module" is on).

## Splitter

Cut big recordings into smaller parts without re-encoding: it takes seconds and keeps full quality.
Drop a video onto the window (or press **Choose a video**), then pick:

- **By size**: the largest a part may be (100 / 200 / 350 / 500 MB or your own number). Guinevere works out
  the number of parts, checks every part after cutting, and splits again into more parts if one came out
  too big. 350 MB keeps parts safely under a 400 MB upload limit.
- **Manual**: move through the video (preview, 10-second skips, or type a time), press **Split here** to add
  cuts, untick parts you don't want (they're deleted), ✕ joins a part with the one before.
  Keys work wherever you clicked in the pop-up (not while typing in a text box): **← →** 1 second,
  **↑ ↓** 5 seconds, **Page Up / Down** 1 minute, **Home / End**, **S** splits here. The preview follows
  the marker while you drag or hold a key: small pictures made from the video's keyframes show at once
  (in `data/cache/thumbs`, made in the background when the pop-up opens), and the exact frame
  replaces them as soon as the video has caught up.

Parts are saved **next to the original** or in the **Guinevere folder** (`downloads\Splitter`), always inside a
folder named after the video, as `<name>\<name> - part 01.mp4`, `part 02`, … Splitting the same video again
makes `<name> (2)` instead of overwriting. Without re-encoding a cut can only happen on a keyframe, so each cut lands
on the nearest keyframe at or after the chosen time (usually within a second or two).
The preview plays MP4 (H.264) and WebM; other formats still split, you just type the times.

## Share (LocalSend)

Send and receive files with phones and computers that have the free [LocalSend](https://localsend.org) app,
on the same Wi-Fi. Guinevere speaks LocalSend's own protocol, so it simply shows up in their device list.

- **Receiving**: switch on **Visible** on the Share page (or let it start with Guinevere, Settings > Share).
  When someone sends you something, an Accept / Decline pop-up appears on any page. Tick
  **Always accept from this device** to skip the pop-up next time. Files go to `downloads\LocalSend`
  (folders keep their structure; nothing is overwritten, a second `photo.jpg` becomes `photo (2).jpg`).
  Text and links arrive as messages in Transfers with a **Copy** button.
- **Sending**: drop files or folders on the Share page (or click to choose), pick a device, press **Send**.
  The other device is asked to accept. **Send text or a link instead** sends a message.
- **Not listed?** Make sure LocalSend is open on the other device and on the same Wi-Fi, press the refresh
  button (it also scans the network, for routers that block discovery), or use **Add by IP address**.
- **Safety**: transfers are encrypted (HTTPS with a certificate Guinevere makes once and keeps in `data\share`).
  Turn on **Ask for a PIN before receiving** on shared Wi-Fi so strangers can't send you files.
- The first time it starts, **Windows Firewall asks whether to allow Python on networks**. Allow it on
  **private networks**, or other devices won't be able to reach this PC.
- It uses port 53317 like LocalSend. If the LocalSend app is also open on this PC, Guinevere uses the next free
  port automatically.

## Save page
Paste any web page's link in the Downloader and press **Fetch**. When the link has no video, Guinevere offers to
keep the page itself (and the Download options pop-up has **Save the web page instead** for pages that do).
- **What to keep:** the text as a Word file, the pictures in their own folder, or both. The main text only:
  menus, footers, cookie banners, ads and "related" boxes are left out.
- **Pictures:** the biggest version of each is downloaded; icons, logos and tracking pixels under 100 px (or 300 px)
  are skipped unless you choose *Keep all*. *Mark where each picture was* puts "[picture 3]" in the text.
- **Let the page load fully first:** for Threads, Instagram and other sites that build the page as it opens, the
  page is loaded in a hidden window (and scrolled) before it's read. A few seconds slower.
- Saved in `downloads\Pages\<site>_<page>` (for example `wikipedia_Bengal_tiger`); a number is added if that
  folder exists. One page only: nothing else on the site is followed. The Extractor links here too.

## Papers
Search research papers by topic, title, author or DOI and download the **free, legal** copies.
- Searches [OpenAlex](https://openalex.org), a free catalogue of hundreds of millions of papers. Free copies come
  from arXiv, PubMed Central, open-access publishers and authors' own copies. Nothing comes from shadow libraries.
- Filter by years, sort by relevance, citations or newest, or show only papers with a free copy. Each result shows
  its authors, journal, year, citations, abstract and where its free copy is.
- Tick papers and press **Download**: PDFs go to `downloads\Papers\<your search>` as `Year - Author - Title.pdf`.
  A paper with no free copy gets **Copy citation** instead (for your library, or to email the author).

## ChatGPT (optional)
Settings > ChatGPT > **Sign in with ChatGPT** lets Guinevere use your ChatGPT Plus or Pro plan. No API key.
- It follows OpenAI's "Sign in with ChatGPT" for open-source and locally run apps: your browser opens, you sign in
  and allow plan use, and the answer comes back to Guinevere on 127.0.0.1. The sign-in is kept in
  `data\chatgpt\` on this PC and is revoked when you press **Disconnect**.
- **Nothing is sent until you press a ChatGPT button.** Each module's button has its own switch
  (Settings > ChatGPT > What may use it):
  - Downloader: **Summary and chapters** on a finished video with a transcript or subtitles (a Word file next to it).
  - Save page: **A short summary at the top** of the Word file.
  - Splitter (Manual): **Suggest cut points** where the topic changes (Whisper transcribes first if needed).
  - Extractor: **Read again with ChatGPT** for handwriting, Bangla, tables and forms. This one sends the picture.
  - Projects (Create task): **Turn text into tasks** from a pasted message or notes.
  - Papers: **Explain simply** and **Suggest search words**.
  - Faceclaims (below) needs it to work at all.
- Set Guinevere's weekly limit in ChatGPT > Settings > Usage. When it's reached Guinevere stops and says so; it
  never uses paid ChatGPT credits.

## Faceclaims
Describe a look (gender, age range, hair, eyes, anything else) and get actors and actresses who match it, for
roleplay faceclaims. ChatGPT suggests names; each one is then checked on Wikidata, which also gives the photo.
**Adults only:** anyone who can't be confirmed as 18 or older by their real date of birth is left out, whatever
ChatGPT said, as are people who have died. Hair colour is often dyed for roles, so traits Guinevere is unsure of are
marked with "~". Star a person to keep them under **Saved**.

## Progress and the corner card
- Everything that runs shows its progress: downloads, splits, saved pages and PDF downloads with a bar (filled when
  the amount is known, sliding when it can't be, such as while ChatGPT is thinking), and Faceclaims and
  Suggest cut points as steps ("Checking each name on Wikidata · 5 of 20", "Transcribing with Whisper · 34% · 3:12
  left"), each with a **Stop** button.
- **The corner card** (tucked into the bottom-right corner of the page) lists what's running on other pages, with
  progress (560 px wide; on Home 400 px with icon-only buttons, and Home's text bar keeps clear of it). Each item has
  **Stop** on the same line as its progress, downloads also **Pause** / **Resume** (yt-dlp keeps the half-done file, so it
  carries on where it stopped), and downloads, splits, saved pages and papers have **Open folder**. Click an item to
  go there; click the header to fold it. Finished items stay ("Done", "Failed", "Stopped") until you dismiss them.
  The card hides while a pop-up is open. A paused download shows **Resume** in the Downloader's queue too.
- **Hover:** buttons, fields, cards and rows get a soft lavender glow on the border (brighter on main buttons, pink
  on Stop), never a fill.
- **The ding:** when something finishes while you're on another page, Windows plays a soft two-note sound.
  Settings > General > *Sound when something finishes* turns it off; **Play** lets you hear it.

## Performance

- Downloads (yt-dlp, and Whisper transcripts after them) run in a separate background process, so a busy
  download can't slow the window down. If that process ever crashes, the job is marked failed and a fresh one
  starts for the next download.
- yt-dlp is loaded in the background at startup, so the first Look up doesn't stall.
- The window asks for updates every 0.4 s only while something is running, every 1.5 s when idle, and every
  5 s while minimised. List rows are updated in place instead of being rebuilt.
- **Settings > General > Reduce visual effects** turns off glows and animations for slower PCs.
- **Name and icon.** The app is called Guinevere. Its icon is `val/assets/guinevere.ico`: on Windows, Guinevere gets
  its own taskbar entry with that icon instead of Python's, and the window shows it too. There's no logo inside the
  app: an icon strip on the left and a breadcrumb bar on top stay put while the page scrolls.
- **Moved the data folder yourself?** Settings > General > Data folder > Browse points Guinevere at the new place
  (the same as `python main.py --data-folder <path>`). It's used from the next start.
- **Using the whole PC.** Two downloads run at once (each in its own worker process, 8 connections each);
  Whisper on the processor uses up to 8 threads (faster-whisper's default is 4); the Extractor reads up to
  3 images at once, each Tesseract limited to 4 threads so they don't fight over cores. Smaller PCs get less.
- **Tool checks keep themselves current.** The last check's results are saved in `data\tools\status.json`, so
  the Tools list is filled in as soon as Guinevere starts. About 8 seconds after start-up Guinevere checks again in the
  background if the last check is more than 6 hours old (otherwise it only looks, offline, for tools whose installed
  version changed), and again every 6 hours while it stays open. **Check all** still checks right away.
- **Whisper on the graphics card.** In Settings > Tools & updates, under Whisper, *Transcribe on* chooses the
  Processor (the default) or an NVIDIA Graphics card. The first time you pick the graphics card, **Set up**
  downloads NVIDIA's cuBLAS and cuDNN 9 libraries (about 1.2 GB) into `data\tools\cuda` (nothing on C:, nothing
  system-wide), then tests the card by transcribing a second of silence. Only the NVIDIA driver must already be
  installed. Whisper runs in float16 on the card (RTX 50-series cards can't use int8_float16) and int8 on the
  processor. If the card fails during a transcript (driver, libraries, memory), Guinevere says so in the log and
  transcribes that file again on the processor. **Remove libraries** deletes the folder and goes back to the
  processor.

## Where things go

Guinevere uses the `data` folder next to the `main.py` you start. To use a different one (for example after moving
the project), run once: `python main.py --data-folder "E:\Guinevere\data"`. It's remembered in
`%APPDATA%\VAL\data-folder.txt` and works whichever copy of Guinevere you start; `--data-folder reset` forgets it.
The console shows the folders in use each time Guinevere starts.
The caches of the tools Guinevere runs (pip, Deno, Hugging Face) go to `data\cache` too, not the C: drive
(unless you've set PIP_CACHE_DIR, DENO_DIR or HF_HOME yourself).

```
downloads/               default download folder (Downloader, Splitter, LocalSend, Pages, Papers subfolders)
data/                    (or the folder set with: python main.py --data-folder "E:\Guinevere\data")
  settings.json          remembered choices, yt-dlp channel, last-checked time
  tools/bin/             deno, ffmpeg, ffprobe (Guinevere's own copies, used before anything on PATH)
  tools/tesseract/       Tesseract and its languages, for the Extractor
  tools/cuda/            NVIDIA's libraries, only if you set up Whisper on the graphics card
  models/whisper/<name>/ downloaded Whisper models
  share/                 this PC's LocalSend certificate (keeps the same identity between runs)
  projects/              projects.json: your boards (and a .bak copy)
  share/texts/           text you sent from Share, as Word files
  chatgpt/               the ChatGPT sign-in (credentials.json) and this PC's anonymous host ID; never share it
```

## Code layout

```
main.py                              starts the main window
val/config.py                        paths + settings.json
val/modules/downloader/options.py    the user's choices → yt-dlp arguments
val/modules/downloader/engine.py     look up links, run download jobs (progress, cancel, errors)
val/modules/downloader/transcribe.py Whisper → .txt / .srt
val/modules/splitter/engine.py       probe a video (ffprobe), plan and run splits (ffmpeg segment muxer, stream copy)
val/modules/projects/store.py        Projects: checks and saves the boards document
val/modules/share/                   LocalSend: protocol.py (identity, devices), discovery.py (multicast + scan), service.py (receive server, sending)
val/tools/                           tool update checks, Whisper model manager, gpu.py (graphics card)
val/app/window.py                    opens the pywebview window
val/app/api.py                       the Python API the web UI calls (window.pywebview.api.*)
val/webui/                           the UI, no build step: index.html, app.css + matte.css + guinevere.css + flat.css
                                     (flat.css is the current look), app.js, projects.js (boards), extractor.js,
                                     home.js (Home's text bar and rules), more.js (Save page, Papers, Faceclaims,
                                     ChatGPT, the corner card)
val/modules/webpage/                 Save page: extract.py (main text and pictures), save.py (folder, Word file)
val/modules/papers/openalex.py       Papers: search, free-copy links, PDF downloads
val/modules/chatgpt/                 auth.py (Sign in with ChatGPT), client.py (Responses stream), tasks.py
                                     (each module's request), faceclaims.py (suggestions + Wikidata adult check)
val/net.py, val/docx_simple.py       small HTTP helpers and a plain Word writer (standard library only)
val/app/api_more.py                  the API for the modules above
val/ui/                              the old Tkinter UI (python main.py --classic)
tests/                               pytest, runs offline (yt-dlp is faked)
```

The downloader logic doesn't depend on the UI, so other Guinevere modules can call it directly:

```python
from val.modules.downloader.engine import Job, run_job
from val.modules.downloader.options import DownloadOptions

job = Job(url="https://youtu.be/…", title="", options=DownloadOptions(output_dir="E:/Music", mode="audio"))
run_job(job, on_change=lambda j: print(j.state.value, j.fraction), on_log=print)
print(job.files)
```

## Notes

- After updating yt-dlp or Whisper in Settings, restart Guinevere.
- Age-restricted or "confirm you're not a bot" videos need a signed-in session; that isn't supported yet.
- If Guinevere is later packaged as a single .exe, pip updates won't work from inside it.
