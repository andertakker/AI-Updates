#!/usr/bin/env python3
"""Robot de AI Updates.
Lee fuentes oficiales (blogs y versiones en GitHub) y medios de IA,
y escribe data/updates.json y data/news.json. Solo usa la librería estándar.
"""
import html
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

GH = "https://github.com/%s/releases.atom"

# (nombre de la IA, categoría, dirección de la fuente, tipo)
# Categorías: tx = texto, au = audio, vi = vídeo, im = imagen
# Tipos: blog = entradas de un blog oficial, release = versiones publicadas en GitHub
UPDATES = [
    ("OpenAI", "tx", "https://openai.com/news/rss.xml", "blog"),
    ("Google AI", "tx", "https://blog.google/technology/ai/rss/", "blog"),
    ("Google DeepMind", "tx", "https://deepmind.google/blog/rss.xml", "blog"),
    ("Hugging Face", "tx", "https://huggingface.co/blog/feed.xml", "blog"),
    ("Claude Code", "tx", GH % "anthropics/claude-code", "release"),
    ("Ollama", "tx", GH % "ollama/ollama", "release"),
    ("ElevenLabs", "au", "https://elevenlabs.io/blog/rss.xml", "blog"),
    ("ElevenLabs SDK", "au", GH % "elevenlabs/elevenlabs-python", "release"),
    ("Whisper", "au", GH % "openai/whisper", "release"),
    ("whisper.cpp", "au", GH % "ggerganov/whisper.cpp", "release"),
    ("Fish Speech", "au", GH % "fishaudio/fish-speech", "release"),
    ("F5-TTS", "au", GH % "SWivid/F5-TTS", "release"),
    ("LTX-2", "vi", GH % "Lightricks/LTX-2", "release"),
    ("ComfyUI", "im", GH % "Comfy-Org/ComfyUI", "release"),
    ("InvokeAI", "im", GH % "invoke-ai/InvokeAI", "release"),
    ("Diffusers", "im", GH % "huggingface/diffusers", "release"),
    ("Stable Diffusion WebUI", "im", GH % "AUTOMATIC1111/stable-diffusion-webui", "release"),
]

# (nombre del medio, dirección del feed)
NEWS = [
    ("TechCrunch", "https://techcrunch.com/category/artificial-intelligence/feed/"),
    ("The Verge", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"),
    ("VentureBeat", "https://venturebeat.com/category/ai/feed/"),
    ("Ars Technica", "https://arstechnica.com/ai/feed/"),
    ("MIT Technology Review", "https://www.technologyreview.com/topic/artificial-intelligence/feed"),
    ("The Decoder", "https://the-decoder.com/feed/"),
]

MAX_UPDATES, MAX_NEWS = 200, 60
UPDATE_DAYS, NEWS_DAYS = 45, 14

BIG = re.compile(
    r"\b(introducing|introduces|launch(es|ed)?|announc\w*|unveil\w*|debut\w*|new model|"
    r"now available|open[- ]sourc\w*|major|gpt-?\d\w*|gemini \d\w*|claude \d\w*|sora|veo)\b",
    re.I,
)
MAINT = re.compile(
    r"\b(fix(es|ed)?|bug\w*|patch\w*|hotfix|stability|maintenance|minor|improv\w*|"
    r"tweak\w*|deprecat\w*|security update)\b",
    re.I,
)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "AI-Updates-Bot/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def clean(text, n=220):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    return text[: n - 1].rsplit(" ", 1)[0] + "…"


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def parse_feed(data):
    """Lee RSS o Atom y devuelve una lista de {title, desc, link, date}."""
    root = ET.fromstring(data)
    out = []
    for el in root.iter():
        if local(el.tag) not in ("item", "entry"):
            continue
        f = {}
        for ch in el:
            k = local(ch.tag)
            if k == "link":
                href = ch.get("href") or (ch.text or "").strip()
                if href and ("link" not in f or ch.get("rel") == "alternate"):
                    f["link"] = href
            elif k in ("title", "description", "summary", "content",
                       "pubDate", "published", "updated", "date"):
                f.setdefault(k, (ch.text or "").strip())
        out.append({
            "title": clean(f.get("title", ""), 160),
            "desc": clean(f.get("description") or f.get("summary") or f.get("content") or ""),
            "link": f.get("link", ""),
            "date": parse_date(f.get("pubDate") or f.get("published")
                               or f.get("updated") or f.get("date")),
        })
    return out


def classify(title, kind):
    """Decide si una actualización es grande o de mantenimiento (reglas simples)."""
    if kind == "release":
        m = re.search(r"v?(\d+)\.(\d+)(?:\.(\d+))?", title)
        if m and int(m.group(2)) == 0 and int(m.group(3) or 0) == 0:
            return "grande"
        return "grande" if BIG.search(title) and not MAINT.search(title) else "mant"
    if BIG.search(title):
        return "grande"
    if MAINT.search(title):
        return "mant"
    return "grande"


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    try:
        with open(path, encoding="utf-8") as fh:
            if fh.read() == text:
                return False
    except Exception:
        pass
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return True


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    now = datetime.now(timezone.utc)
    updates = load("data/updates.json")
    news = load("data/news.json")
    ok = fail = 0

    seen = {u.get("u") for u in updates}
    for ia, cat, url, kind in UPDATES:
        try:
            added = 0
            for it in parse_feed(fetch(url))[:15]:
                if not it["link"] or it["link"] in seen or not it["title"]:
                    continue
                d = min(it["date"] or now, now)
                if now - d > timedelta(days=UPDATE_DAYS):
                    continue
                title = it["title"]
                if kind == "release" and ia.lower() not in title.lower():
                    title = f"{ia} {title}"
                updates.append({"ia": ia, "c": cat, "tp": classify(it["title"], kind),
                                "t": title, "d": it["desc"], "u": it["link"], "ts": iso(d)})
                seen.add(it["link"])
                added += 1
            ok += 1
            print(f"OK    {ia}: {added} nuevas")
        except Exception as e:
            fail += 1
            print(f"ERROR {ia} ({url}): {str(e)[:100]}")

    seen = {n.get("u") for n in news}
    for source, url in NEWS:
        try:
            added = 0
            for it in parse_feed(fetch(url))[:10]:
                if not it["link"] or it["link"] in seen or not it["title"]:
                    continue
                d = min(it["date"] or now, now)
                if now - d > timedelta(days=NEWS_DAYS):
                    continue
                news.append({"t": it["title"], "u": it["link"], "s": source, "ts": iso(d)})
                seen.add(it["link"])
                added += 1
            ok += 1
            print(f"OK    {source}: {added} nuevas")
        except Exception as e:
            fail += 1
            print(f"ERROR {source} ({url}): {str(e)[:100]}")

    cut_u = iso(now - timedelta(days=UPDATE_DAYS))
    cut_n = iso(now - timedelta(days=NEWS_DAYS))
    updates = sorted((u for u in updates if u.get("ts", "") >= cut_u),
                     key=lambda u: u["ts"], reverse=True)[:MAX_UPDATES]
    news = sorted((n for n in news if n.get("ts", "") >= cut_n),
                  key=lambda n: n["ts"], reverse=True)[:MAX_NEWS]

    changed = save("data/updates.json", updates) | save("data/news.json", news)
    print(f"Fuentes correctas: {ok}, con error: {fail}. Datos cambiados: {changed}")
    if ok == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
