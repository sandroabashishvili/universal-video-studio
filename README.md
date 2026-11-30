# Universal Video Studio (`~/workspace_tools/video_studio`)

მსუბუქი, უნივერსალური ვიდეო-კონვეიერი და სამომავლო Desktop სტუდია (`Python + FFmpeg + Pillow + edge-tts`).

## სწრაფი გაშვება (CLI)

```bash
cd /home/sandro/workspace_tools/video_studio

# Hessen Aktuell-ის ბოლო სიახლეებიდან 9:16 შორტის რენდერი:
.venv/bin/python cli.py hessen --mode news --count 3 --format 9:16

# Hessen Aktuell-ის ვაკანსიებიდან 9:16 შორტის რენდერი:
.venv/bin/python cli.py hessen --mode jobs --count 3 --format 9:16

# ნებისმიერი scenes.json-ის რენდერი:
.venv/bin/python cli.py render samples/hessen_news_2026-11-29.json
```

მზა ვიდეოები ინახება `S:\Video_Studio\output\` (`/mnt/s/Video_Studio/output/`) საქაღალდეში, რომ WSL დისკი (`ext4.vhdx`) არ გაიბეროს.
