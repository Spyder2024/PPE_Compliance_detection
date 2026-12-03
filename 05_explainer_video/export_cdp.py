#!/usr/bin/env python3
"""Pure Chrome DevTools Protocol (CDP) 1080p 30 FPS exporter for PaperMorph chapters.
Drives the exact PaperMorph SVG engine (P.t = t; evalTo(t)) without requiring Playwright,
mixes the two-host voice clips + ducked ambient BGM + micro-SFX to -16 LUFS, and writes
05_explainer_video/PPE_NotebookLM_Explainer.mp4 + .srt.
"""

from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import tempfile
import time
import wave
from pathlib import Path

import httpx
import numpy as np
import websockets

ROOT = Path(__file__).resolve().parent
SITE_DIR = ROOT / "site" / "ppe-overview"
OUT_MP4 = ROOT / "PPE_NotebookLM_Explainer.mp4"
OUT_SRT = ROOT / "PPE_NotebookLM_Explainer.srt"
CHROME_EXE = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")

BASE_URL = "http://127.0.0.1:8765/ppe-overview/ch01/index.html"
FPS = 30
RATE = 48000
W, H = 1920, 1080

FLAT_CSS = (
    "html, body { margin: 0 !important; padding: 0 !important; overflow: hidden !important; background: #f8fafc !important; }"
    "#bar, #nav, #menu, .paused-mark, #hint, #caption { display: none !important; }"
    "#frame { position: fixed !important; inset: 0 !important; width: 1920px !important; height: 1080px !important; max-width: none !important; max-height: none !important; border-radius: 0 !important; box-shadow: none !important; margin: 0 !important; transform: none !important; }"
    "#frame svg { width: 1920px !important; height: 1080px !important; display: block !important; }"
)


async def cdp(ws, mid: int, method: str, params: dict | None = None) -> dict:
    await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        data = json.loads(await ws.recv())
        if data.get("id") == mid:
            return data


def decode_audio(path: Path) -> np.ndarray:
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "2", "-ar", str(RATE), "-"]
    )
    return np.frombuffer(raw, dtype=np.int16).reshape(-1, 2).astype(np.float32) / 32768.0


def put(track: np.ndarray, at: float, clip: np.ndarray, gain: float = 1.0, stop: float | None = None) -> None:
    i = round(at * RATE)
    j = min(len(track), i + len(clip), round(stop * RATE) if stop is not None else len(track))
    if j > i:
        track[i:j] += clip[: j - i] * gain


def srt_ts(sec: float) -> str:
    ms = round(sec * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


async def export_chapter(cdp_port: int) -> None:
    targets = httpx.get(f"http://127.0.0.1:{cdp_port}/json/list", timeout=5.0, trust_env=False).json()
    page = next(t for t in targets if t.get("type") == "page")
    ws_url = page["webSocketDebuggerUrl"]

    async with websockets.connect(ws_url, max_size=30 * 1024 * 1024, proxy=None) as ws:
        mid = 1
        await cdp(ws, mid, "Page.enable"); mid += 1
        await cdp(ws, mid, "Emulation.setDeviceMetricsOverride", {
            "width": W, "height": H, "deviceScaleFactor": 1, "mobile": False
        }); mid += 1

        async def eval_js(expr: str):
            nonlocal mid
            res = await cdp(ws, mid, "Runtime.evaluate", {
                "expression": expr, "returnByValue": True, "awaitPromise": True
            }); mid += 1
            return res.get("result", {}).get("result", {}).get("value")

        async def open_beat(idx: int) -> None:
            nonlocal mid
            await cdp(ws, mid, "Page.navigate", {"url": f"{BASE_URL}?beat={idx}&t=0"}); mid += 1
            for _ in range(80):
                ready = await eval_js("typeof P !== 'undefined' && P && typeof evalTo === 'function' && P.end > 0")
                if ready:
                    break
                await asyncio.sleep(0.1)
            await eval_js(
                f"(() => {{ const s = document.createElement('style'); s.textContent = {json.dumps(FLAT_CSS)}; document.head.appendChild(s); }})()"
            )
            await eval_js(
                "Promise.all([...document.querySelectorAll('image')].map(i => new Promise(r => { const im = new Image(); im.onload = im.onerror = r; im.src = i.getAttribute('href') || ''; })))"
            )
            await asyncio.sleep(0.15)

        # Pass 1: probe beat lengths, captions, and SFX timestamps from PaperMorph engine
        await open_beat(0)
        n_beats = int(await eval_js("BEATS.length"))
        beat_info = []
        all_sfx = []
        cues = []
        offset = 0.0

        for idx in range(n_beats):
            if idx > 0:
                await open_beat(idx)
            meta = await eval_js("""({
                id: BEATS[P.i].id,
                end: P.end,
                pre: BEATS[P.i].pre || 0,
                dur: TIMINGS[BEATS[P.i].id].dur,
                cues: ENGINE.captionCues(BEATS[P.i].id),
                sfx: SND.sfx.filter(e => e.beat === BEATS[P.i].id).map(e => ({name: e.name, at: e.at, vol: e.vol}))
            })""")
            end = float(meta["end"])
            pre = float(meta["pre"])
            count = round((offset + end) * FPS) - round(offset * FPS)
            beat_info.append({
                "idx": idx, "id": meta["id"], "start": offset, "end": end,
                "pre": pre, "count": count
            })
            for e in meta["sfx"]:
                all_sfx.append((offset + float(e["at"]), e["name"], float(e["vol"])))
            for k, c in enumerate(meta["cues"]):
                stop = c[2] if len(c) > 2 and c[2] is not None else (meta["cues"][k + 1][0] if k + 1 < len(meta["cues"]) else meta["dur"])
                cues.append((offset + pre + float(c[0]), offset + pre + min(float(stop), end - pre), c[1]))
            offset += end
            print(f"[PROBE] beat {idx} ({meta['id']}): {end:.2f}s ({count} frames)", flush=True)

        total_dur = offset
        print(f"[PROBE] Total duration: {total_dur:.2f}s ({total_dur/60:.2f} min)", flush=True)

        # Write SRT captions
        OUT_SRT.write_text(
            "\n".join(f"{k}\n{srt_ts(a)} --> {srt_ts(b)}\n{txt}\n" for k, (a, b, txt) in enumerate(cues, 1)),
            encoding="utf-8",
        )

        # Mix audio stems: voice + micro-SFX + ducked ambient BGM -> -16 LUFS
        n_samples = round(total_dur * RATE) + RATE
        voice = np.zeros((n_samples, 2), dtype=np.float32)
        effects = np.zeros((n_samples, 2), dtype=np.float32)
        score = np.zeros((n_samples, 2), dtype=np.float32)

        for b in beat_info:
            clip = decode_audio(SITE_DIR / "ch01" / "audio" / "en" / f"{b['id']}.mp3")
            put(voice, b["start"] + b["pre"], clip, 1.0, b["start"] + b["end"])

        sfx_cache: dict[str, np.ndarray] = {}
        for at, name, vol in all_sfx:
            if name not in sfx_cache:
                sfx_path = SITE_DIR / "ch01" / "audio" / "sfx" / f"{name}.mp3"
                if sfx_path.is_file():
                    sfx_cache[name] = decode_audio(sfx_path)
            if name in sfx_cache:
                put(effects, at, sfx_cache[name], 0.5 * vol)

        bgm_path = SITE_DIR / "ch01" / "audio" / "bgm" / "ambient.mp3"
        if bgm_path.is_file():
            bgm = decode_audio(bgm_path)
            # Loop/trim to total_dur at gentle ducked gain (0.12) with 2.5s fade-out
            idx_arr = np.arange(round(total_dur * RATE)) % len(bgm)
            bed = bgm[idx_arr] * 0.12
            fade_n = min(len(bed), int(2.5 * RATE))
            bed[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None]
            score[: len(bed)] = bed

        mix = voice + effects + score
        peak = float(np.abs(mix).max())
        if peak > 0.98:
            mix *= 0.98 / peak

        cache_dir = ROOT / "cache" / "export"
        cache_dir.mkdir(parents=True, exist_ok=True)
        mix_wav = cache_dir / "mix_raw.wav"
        norm_m4a = cache_dir / "mix_norm.m4a"
        with wave.open(str(mix_wav), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(RATE)
            wf.writeframes((np.clip(mix, -1.0, 1.0) * 32767).astype("<i2").tobytes())

        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(mix_wav),
             "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", str(norm_m4a)],
            check=True,
        )
        print("[AUDIO] Mixed voice + SFX + ducked BGM -> -16 LUFS AAC", flush=True)

        # Pass 2: Capture exact 1920x1080 frames from live PaperMorph engine & encode H.264
        enc = subprocess.Popen(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "image2pipe", "-vcodec", "mjpeg", "-r", str(FPS), "-i", "-",
                "-i", str(norm_m4a),
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "copy", "-shortest", "-movflags", "+faststart",
                str(OUT_MP4),
            ],
            stdin=subprocess.PIPE,
        )
        assert enc.stdin is not None

        for b in beat_info:
            await open_beat(b["idx"])
            for f in range(b["count"]):
                t_sec = f / FPS
                await eval_js(f"P.t = {t_sec:.6f}; evalTo({t_sec:.6f});")
                shot = await cdp(ws, mid, "Page.captureScreenshot", {
                    "format": "jpeg", "quality": 92
                }); mid += 1
                enc.stdin.write(base64.b64decode(shot["result"]["data"]))
            print(f"[FRAME] {b['id']}: {b['count']} frames encoded", flush=True)

        enc.stdin.close()
        ret = enc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed with exit code {ret}")
        print(f"[DONE] Exported {OUT_MP4} ({OUT_MP4.stat().st_size:,} bytes)", flush=True)


def main() -> None:
    profile = tempfile.mkdtemp(prefix="pm_cdp_")
    chrome = subprocess.Popen(
        [
            str(CHROME_EXE),
            "--headless=new",
            "--disable-gpu",
            "--remote-debugging-port=9242",
            "--remote-allow-origins=*",
            f"--user-data-dir={profile}",
            f"--window-size={W},{H}",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(30):
            try:
                r = httpx.get("http://127.0.0.1:9242/json/list", timeout=1.0, trust_env=False)
                if r.status_code == 200 and r.text.strip().startswith("["):
                    break
            except Exception:
                pass
            time.sleep(0.3)
        asyncio.run(export_chapter(9242))
    finally:
        if chrome.poll() is None:
            chrome.terminate()
            try:
                chrome.wait(timeout=3)
            except Exception:
                chrome.kill()


if __name__ == "__main__":
    main()
