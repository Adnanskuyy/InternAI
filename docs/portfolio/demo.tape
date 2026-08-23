Output docs/portfolio/assets/demo.gif
Set Shell "pwsh"
Set Width 1400
Set Height 900
Set FontSize 15
Set Padding 2
Set Framerate 16

Type '$env:OPENAI_BASE_URL = "http://localhost:11434/v1"; $env:OPENAI_API_KEY = "ollama"; $env:RAG_MODEL = "qwen3.5:4b"'
Enter
Sleep 2s

Type 'uv run python -X utf8 scripts/ask_cli.py --question "Berapa ukuran zakat fitrah yang harus dikeluarkan?" --conversation-id portfolio-demo --verbose'
Enter
Sleep 165s

Type 'uv run python -X utf8 scripts/ask_cli.py --question "Kalau dibayar dengan uang?" --conversation-id portfolio-demo'
Enter
Sleep 165s

Type 'uv run python -X utf8 scripts/ask_cli.py --question "Bagaimana pendapat kitab Fathul Qarib tentang najis?" --conversation-id portfolio-demo'
Enter
Sleep 60s

Type 'exit'
Enter
