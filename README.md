# Scene

A short clip goes in. Gemini reads it and returns a scene report: a headline, a short narrative, a timeline you can click to seek the video, the people and objects in frame, and flags for the lens you picked.

The model is not hosted here. The server sends the clip to the Gemini API and throws the local file away after 30 minutes.

## Run it

```bash
cd scene_understanding
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cp .env.example .env
```

Put a Gemini API key in `.env` as `GEMINI_API_KEY`. A free key from [Google AI Studio](https://aistudio.google.com/apikey) is enough. The default model is `gemini-3.5-flash-lite`.

```bash
cd frontend && npm install && cd ..
chmod +x scripts/dev.sh
./scripts/dev.sh
```

Open http://127.0.0.1:5173. Pick a sample or upload a short MP4, choose a lens, and press **Read the scene**.

You can leave `GEMINI_API_KEY` empty and paste a key in the page instead. That key stays in the browser tab.

## What the page does

- **General, Workplace safety, Retail floor.** The same clip, read for a different client.
- **Timeline.** Each row seeks the player.
- **Follow-up.** One question against the same clip, while the session is still warm.
- **Copy JSON.** The structured report, for a slide or a handoff.
- **RTSP.** Local only. The browser cannot open `rtsp://`, so ffmpeg records a few seconds on this machine and that clip is what Gemini sees. Turn it off with `LOCAL_RTSP=0` before you put the server on a public network.

Clips longer than 20 seconds are cut to the opening 20. The player then shows the same file the model saw.

## Samples

The three clips in `samples/` are Mixkit stock, trimmed and scaled for the demo, under the [Mixkit Stock Video Free License](https://mixkit.co/license/#videoFree):

- Warehouse floor — Business people walking in the warehouse
- Supermarket aisle — Browsing items in a supermarket
- Shopping street — People walking in the street in Japan

Replace the files and the entries in `backend/app/catalog.py` if you want different scenes.

## GitHub Pages

GitHub Pages can only serve files. It cannot run this Python server, so **Read the scene** will not work on a Pages URL. The repository is the right place to share the code.

To publish the working demo, use a machine with Python, Node, and ffmpeg:

1. Clone the repo, then follow **Run it**. Set `LOCAL_RTSP=0` in `.env` before the server is reachable from the internet.
2. Build the page: `cd frontend && npm run build`
3. Start the server: `.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`
4. Open that port, or put HTTPS in front of it. The built page and `/api` are then the same site.

The Gemini key stays in `.env` on that machine. It is not part of this repository.
