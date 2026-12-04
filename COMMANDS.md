# Video Studio — ყოველდღიური ბრძანებების ცნობარი

განახლებულია: 2026-12-03. ყველა `bash` ბრძანება Ubuntu/WSL ტერმინალისთვისაა.
ბრძანებები საჭიროების მიხედვით გაუშვი; მთელი ფაილი ერთიანად არ გაუშვა.
`~` და `_` წინ უკუღმა დახრილი ხაზი არ დაამატო.

- მთავარი აღწერა და აღდგენის ინსტრუქცია: [README.md](README.md)
- საერთო სისტემური ცნობარი: [../../docs/terminal_commands_reference.md](../../docs/terminal_commands_reference.md)

> **მნიშვნელოვანი წესი:** ორი ვიდეოს გენერაცია ორ ტერმინალში ერთდროულად არ გაუშვა (ორივე იყენებს `GTX 1070`-ის 8 GB VRAM-ს). ზედიზედ გასაშვებად გამოიყენე `&&`.

---

## 1. სწრაფი გაშვება — ბოლო დღის სიახლეებიდან (ავტომატურად)

**Hessen Aktuell — დღის სიახლეები** (ავტომატურად იღებს ბოლო ფაილს, გერმანული + `kokoro:martin`):

```bash
~/workspace_tools/video_studio/run_hessen_video.sh
```

**Hessen Aktuell — დღის ვაკანსიები** (`jobs_latest.json`-იდან, 3 სხვადასხვა ქალაქი, მინ. 3+ დღე ვადამდე, `kokoro:martin`):

```bash
~/workspace_tools/video_studio/run_hessen_jobs_video.sh
```

**SmartSignalHub — ბიტკოინ / კრიპტო სიახლეები** (ავტომატურად იღებს ბოლო ფაილს, ინგლისური + `kokoro:am_michael`):

```bash
~/workspace_tools/video_studio/run_video.sh "$(ls -1 ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json | tail -n 1)"
```

**სამივე ზედიზედ (ერთმანეთის მიყოლებით, უყურადღებოდ):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh && ~/workspace_tools/video_studio/run_hessen_jobs_video.sh && ~/workspace_tools/video_studio/run_video.sh "$(ls -1 ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json | tail -n 1)"
```

---

## 2. გაშვება კონკრეტული ფაილით (ენას და ბრენდს თვითონ ხვდება)

```bash
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-02.json
~/workspace_tools/video_studio/run_video.sh ~/portfolio_projects/hessen_aktuell/shared/data/news/news_items_2026-12-02.json
```

---

## 3. პარამეტრები (ნებისმიერ ბრძანებას ემატება ბოლოში)

**ფორმატის არჩევა (`9:16` Shorts/Reels/TikTok, `16:9` YouTube, `1:1` Feed):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --format 16:9
~/workspace_tools/video_studio/run_hessen_video.sh --format 1:1
```

**ჩამწვარი სუბტიტრების გამორთვა (YouTube-ისთვის `.srt` ფაილი მაინც შეიქმნება):**

```bash
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-02.json --no-subtitles
```

**ამბების რაოდენობა (default: `3`):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --count 4
```

**სატესტო გაშვება ისტორიის იგნორირებით (არ გამოტოვებს ძველ ამბებს და არ ჩაწერს `posted_history.json`-ში):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --ignore-history
```

**ფონური მუსიკა (`--music`, default: `auto` — ავტომატურად იღებს `S:\Video_Studio\music\`-დან):**

```bash
# მუსიკის გამორთვა (მხოლოდ დიქტორის ხმა):
~/workspace_tools/video_studio/run_hessen_video.sh --music none

# კონკრეტული ტრეკის მითითება:
~/workspace_tools/video_studio/run_hessen_video.sh --music /mnt/s/Video_Studio/music/hessen_news.mp3
```

*(თუ `S:\Video_Studio\music\` ცარიელია, ვიდეო უპრობლემოდ მხოლოდ ხმით დარენდერდება. ფაილის სახელში `hessen` ან `smartsignalhub` მიწერით პროექტისთვის შესაბამისი ტრეკი აირჩევა).*

**კონკრეტული თარიღი (`run_hessen_video.sh`-ისთვის):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --date 2026-12-02
```

**ხმის შეცვლა (`--voice`):**

```bash
# ინგლისური ხმები (Kokoro-82M):
#   kokoro:am_michael  (კაცი, default)
#   kokoro:af_heart    (ქალი)
#   kokoro:am_adam     (კაცი)
#   kokoro:af_sarah    (ქალი)
#   piper:ryan_high    (ალტერნატივა Piper)
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-02.json --voice kokoro:af_heart

# გერმანული ხმები:
#   kokoro:martin             (Kokoro-82M გერმანული, default — ნორმალიზატორით და ბუნებრივი პაუზებით)
#   piper:thorsten_emotional  (ალტერნატივა Piper)
#   piper:thorsten_high
~/workspace_tools/video_studio/run_hessen_video.sh --voice piper:thorsten_emotional
```

**ენის ან პრესეტის იძულებითი შეცვლა (default ორივეზე `auto`):**

```bash
# ინგლისური კრიპტო სიახლეების გერმანულად გადათარგმნა და გახმოვანება:
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-02.json --lang de --preset smartsignalhub
```

---

## 4. Windows PowerShell-იდან გაშვება

```powershell
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_hessen_video.sh
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_hessen_jobs_video.sh
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_video.sh /home/sandro/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-03.json
```

---

## 5. სად ინახება ფაილები (`S:\Video_Studio\`)

- **მზა ვიდეოები:**
  - `S:\Video_Studio\output\hessen_aktuell_animated\YYYY-MM-DD\`
  - `S:\Video_Studio\output\hessen_jobs_animated\YYYY-MM-DD\`
  - `S:\Video_Studio\output\smartsignalhub_animated\YYYY-MM-DD\`
- **ფონური მუსიკა (სურვილისამებრ, royalty-free `.mp3`/`.wav`/`.m4a`):**
  - `S:\Video_Studio\music\`
- **გამოქვეყნებული ამბების ისტორია (დუბლიკატების დაცვა):**
  - `S:\Video_Studio\state\posted_history.json`
- **AI მოდელების ქეში:**
  - `S:\Video_Studio\models\`

თითოეულ `output/.../YYYY-MM-DD/` საქაღალდეში იქმნება:
- `*.mp4` — მზა ანიმირებული ვიდეო
- `*_thumbnail.png` — მზა ქავერი YouTube / TikTok / Facebook-ისთვის
- `*.srt` — სინქრონიზებული სუბტიტრები (YouTube ავტო-თარგმნისთვის 100+ ენაზე)
- `*_caption.txt` — მზა სათაური, აღწერა, წყაროები და ჰეშთეგები
- `*_props.json` — სცენარი და ტაიმინგები
- `assets/` — დახატული AI ფოტოები, დამუშავებული `.wav` ხმები (და მუსიკა, თუ გამოიყენა)

---

## 6. Remotion ვიზუალური პრევიუ (სურვილისამებრ)

```bash
cd ~/workspace_tools/video_studio/remotion && npx remotion studio
```

Ctrl+C აჩერებს სტუდიას.

---

## 7. დიაგნოსტიკა და ხარისხის შემოწმება

GPU და თავისუფალი VRAM:

```bash
nvidia-smi
```

Unit ტესტები და TypeScript შემოწმება:

```bash
cd ~/workspace_tools/video_studio && .venv/bin/python -m unittest discover -s tests -v
cd ~/workspace_tools/video_studio && remotion/node_modules/.bin/tsc -p remotion/tsconfig.json --noEmit && echo "TSC_OK"
```

სრული აუდიტი `code_quality` სისტემით:

```bash
cd ~/workspace_tools/code_quality && bash scripts/run_full.sh --project video-studio
```

ბოლო დაგენერირებული ვიდეოების სია:

```bash
ls -lht /mnt/s/Video_Studio/output/*/*/*.mp4 2>/dev/null | head -n 10
```
