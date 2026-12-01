# Universal Video Studio (`~/workspace_tools/video_studio`)

100% ლოკალური, უფასო (0 API გასაღები) ვიდეო-კონვეიერი და სტუდია `Hessen Aktuell`-ისა და სხვა პროექტებისთვის.

## სწრაფი გაშვება (1 ბრძანებით, Ubuntu ტერმინალიდან)

```bash
# 1) ნებისმიერი news_items_*.json ფაილიდან (ენას და ბრენდს თვითონ ხვდება!):
~/workspace_tools/video_studio/run_video.sh ~/portfolio_projects/hessen_aktuell/shared/data/news/news_items_2026-11-30.json
~/workspace_tools/video_studio/run_video.sh ~/SmartSignalHub/platform_v2/public_site/news/data/news_items_2026-11-30.json

# 2) Hessen Aktuell-ის ბოლო სიახლეებიდან პირდაპირ:
~/workspace_tools/video_studio/run_hessen_video.sh

# სურვილისამებრ პარამეტრებით (მაგ. 16:9 ფორმატი ან რაოდენობა):
~/workspace_tools/video_studio/run_video.sh <ფაილი.json> --format 16:9 --count 3
```

## სად რა ინახება
- **კოდი, პრესეტები, ადაპტერები (ბექაფდება):** `~/workspace_tools/video_studio/`
- **ჩამოტვირთული AI მოდელები (არ სჭირდება ბექაფი — 1 ბრძანებით თავიდან იწერება):**
  - TTS ხმები: `S:\Video_Studio\models\tts\` (`/mnt/s/Video_Studio/models/tts/`)
  - AI მხატვრის ქეში (`HF_HOME`): `S:\Video_Studio\models\hf_cache\` (`/mnt/s/Video_Studio/models/hf_cache/`)
- **გამზადებული ვიდეოები და ტესტები:** `S:\Video_Studio\output\` (`/mnt/s/Video_Studio/output/`)

## დამტკიცებული ლოკალური მოდელები (ყველა ღია კოდია, Hugging Face-ზე)
1. **გერმანული ხმა (TTS):** `rhasspy/piper-voices` → `de/de_DE/thorsten_emotional/medium/de_DE-thorsten_emotional-medium.onnx` (Piper TTS, CPU, 0 VRAM)
2. **ლოკალური AI მხატვარი (GTX 1070 8 GB, Pascal `sm_61`):** `Lykon/dreamshaper-8` (`diffusers`, `torch==2.5.1+cu124`, `float32` + attention/VAE slicing)
3. **ლოკალური AI სცენარისტი:** `Ollama` → `qwen2.5:7b` (`ollama pull qwen2.5:7b`)

## ახალ კომპიუტერზე / დისკის შეცვლისას სრული აღდგენა (0-დან)

```bash
cd /home/sandro/workspace_tools/video_studio
python3 -m venv .venv
.venv/bin/pip install --no-cache-dir -r requirements.txt
.venv/bin/pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cu124
.venv/bin/pip install --no-cache-dir "huggingface-hub>=0.25.0,<1.0" diffusers==0.31.0 transformers==4.46.3 accelerate==1.1.1 safetensors
```

პირველი გაშვებისას ყველა მოდელი ავტომატურად ჩამოიწერება Hugging Face-იდან `/mnt/s/Video_Studio/models/` საქაღალდეში (`HF_HOME` / `MODELS_DIR`).
