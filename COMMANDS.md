# Video Studio — ყოველდღიური ბრძანებების ცნობარი

განახლებულია: 2026-12-01. ყველა `bash` ბრძანება Ubuntu/WSL ტერმინალისთვისაა.
ბრძანებები საჭიროების მიხედვით გაუშვი; მთელი ფაილი ერთიანად არ გაუშვა.
`~` და `_` წინ უკუღმა დახრილი ხაზი არ დაამატო.

- მთავარი აღწერა და აღდგენის ინსტრუქცია: [README.md](README.md)
- საერთო სისტემური ცნობარი: [../../docs/terminal_commands_reference.md](../../docs/terminal_commands_reference.md)

> **მნიშვნელოვანი წესი:** ორი ვიდეოს გენერაცია ორ ტერმინალში ერთდროულად არ გაუშვა (ორივე იყენებს `GTX 1070`-ის 8 GB VRAM-ს). ზედიზედ გასაშვებად გამოიყენე `&&`.

---

## 1. სწრაფი გაშვება — ბოლო დღის სიახლეებიდან (ავტომატურად)

**Hessen Aktuell** (ავტომატურად იღებს ბოლო ფაილს, გერმანული + `Thorsten Emotional`):

```bash
~/workspace_tools/video_studio/run_hessen_video.sh
```

**SmartSignalHub** (ავტომატურად იღებს ბოლო ფაილს, ინგლისური + `Kokoro Michael`):

```bash
~/workspace_tools/video_studio/run_video.sh "$(ls -1 ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json | tail -n 1)"
```

**ორივე ზედიზედ (ერთმანეთის მიყოლებით, უყურადღებოდ):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh && ~/workspace_tools/video_studio/run_video.sh "$(ls -1 ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_*.json | tail -n 1)"
```

---

## 2. გაშვება კონკრეტული ფაილით (ენას და ბრენდს თვითონ ხვდება)

```bash
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-01.json
~/workspace_tools/video_studio/run_video.sh ~/portfolio_projects/hessen_aktuell/shared/data/news/news_items_2026-12-01.json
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
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-01.json --no-subtitles
```

**ამბების რაოდენობა (default: `3`):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --count 4
```

**სატესტო გაშვება ისტორიის იგნორირებით (არ გამოტოვებს ძველ ამბებს და არ ჩაწერს `posted_history.json`-ში):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --ignore-history
```

**კონკრეტული თარიღი (`run_hessen_video.sh`-ისთვის):**

```bash
~/workspace_tools/video_studio/run_hessen_video.sh --date 2026-11-30
```

**ხმის შეცვლა (`--voice`):**

```bash
# ინგლისური ხმები (Kokoro-82M — ყველაზე ბუნებრივი):
#   kokoro:am_michael  (კაცი, default)
#   kokoro:af_heart    (ქალი)
#   kokoro:am_adam     (კაცი)
#   kokoro:af_sarah    (ქალი)
#   piper:ryan_high    (ალტერნატივა Piper)
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-01.json --voice kokoro:af_heart

# გერმანული ხმები:
#   kokoro:martin             (Kokoro-82M გერმანული, default — იგივე სტუდიური ოჯახი რაც Michael)
#   piper:thorsten_emotional  (ალტერნატივა Piper)
#   piper:thorsten_high
~/workspace_tools/video_studio/run_hessen_video.sh --voice piper:thorsten_emotional
```

**ენის ან პრესეტის იძულებითი შეცვლა (default ორივეზე `auto`):**

```bash
# ინგლისური კრიპტო სიახლეების გერმანულად გადათარგმნა და გახმოვანება:
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-01.json --lang de --preset smartsignalhub
```

---

## 4. Windows PowerShell-იდან გაშვება

```powershell
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_hessen_video.sh
wsl -d Ubuntu -- /home/sandro/workspace_tools/video_studio/run_video.sh /home/sandro/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-12-01.json
```

---

## 5. სად ინახება მზა ფაილები (`S:\`)

ყოველი რენდერის შემდეგ შედეგები იწერება Windows-ის `S:\` დისკზე:
- `S:\Video_Studio\output\hessen_aktuell_animated\YYYY-MM-DD\`
- `S:\Video_Studio\output\smartsignalhub_animated\YYYY-MM-DD\`

თითოეულ საქაღალდეში დაგხვდება:
- `*.mp4` — მზა ანიმირებული ვიდეო
- `*_thumbnail.png` — მზა ქავერი YouTube / TikTok / Facebook-ისთვის
- `*.srt` — სინქრონიზებული სუბტიტრები (YouTube ავტო-თარგმნისთვის 100+ ენაზე)
- `*_caption.txt` — მზა სათაური, აღწერა, წყაროები და ჰეშთეგები
- `*_props.json` — სცენარი და ტაიმინგები
- `assets/` — დახატული AI ფოტოები და დამუშავებული `.wav` ხმები

---

## 6. Remotion ვიზუალური პრევიუ (სურვილისამებრ)

```bash
cd ~/workspace_tools/video_studio/remotion && npx remotion studio
```

Ctrl+C აჩერებს სტუდიას.

---

## 7. დიაგნოსტიკა და შემოწმება

GPU და თავისუფალი VRAM:

```bash
nvidia-smi
```

კოდის სწრაფი შემოწმება ცვლილებების შემდეგ:

```bash
cd ~/workspace_tools/video_studio && .venv/bin/python -m py_compile cli.py engine/*.py adapters/*.py && echo "PY_OK"
cd ~/workspace_tools/video_studio/remotion && npx tsc --noEmit && echo "TSC_OK"
```

ბოლო დაგენერირებული ვიდეოების სია:

```bash
ls -lht /mnt/s/Video_Studio/output/*/*/*.mp4 2>/dev/null | head -n 10
```
