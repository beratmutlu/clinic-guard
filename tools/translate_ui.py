"""Translate the UI strings (keys of clinicguard.i18n.TR) into de, ru, es, zh with the baseline model and write
clinicguard/locales/<lang>.json. Run from the repo root after adding strings: python tools/translate_ui.py [de ru ...].
Placeholders ({name}) and HTML tags must survive exactly; failing strings are retried, then left out (English shown)."""
import json
import re
import sys
from pathlib import Path

from openai import OpenAI

sys.path.insert(0, ".")
from clinicguard import config  # noqa: E402
from clinicguard.i18n import TR  # noqa: E402

LANGS = {"de": "German", "ru": "Russian", "es": "Spanish", "zh": "Simplified Chinese"}
OUT = Path("clinicguard/locales")
PH = re.compile(r"\{[a-z_]+\}")
TAG = re.compile(r"</?[a-z]+[^>]*>")
prov = config.provider("baseline")
client = OpenAI(base_url=prov.base_url, api_key=prov.api_key, max_retries=5)

PROMPT = """You translate the user interface of ClinicGuard, a web app that lets patients check a cosmetic-surgery \
clinic or surgeon abroad before booking. Translate each English UI string into {lang}.
Rules: natural, concise UI wording a native speaker would expect on a health-consumer website; neutral and
calm tone; keep every placeholder like {{name}} exactly as is; keep HTML tags exactly as is; keep emoji; keep
brand and product names (ClinicGuard, Nemotron, JCI, TPRECD, ISAPS) untranslated. Country and procedure names:
use the usual {lang} names. A Turkish translation is given for context only.
Reply with one JSON object mapping each English string (unchanged, as the key) to its {lang} translation."""


def ok(src: str, dst: str) -> bool:
    return (isinstance(dst, str) and dst.strip() and sorted(PH.findall(src)) == sorted(PH.findall(dst))
            and sorted(TAG.findall(src)) == sorted(TAG.findall(dst)))


def ask(lang: str, items: list[str]) -> dict:
    payload = json.dumps({k: {"tr": TR[k]} for k in items}, ensure_ascii=False)
    r = client.chat.completions.create(model=prov.model, response_format={"type": "json_object"},
                                       messages=[{"role": "system", "content": PROMPT.format(lang=LANGS[lang])},
                                                 {"role": "user", "content": payload}])
    return json.loads(r.choices[0].message.content)


OUT.mkdir(exist_ok=True)
keys = list(TR)
tokens = 0
for code in sys.argv[1:] or LANGS:
    done = {}
    todo = keys[:]
    for attempt in range(3):
        for i in range(0, len(todo), 40):
            got = ask(code, todo[i:i + 40])
            done.update({k: v for k, v in got.items() if k in TR and ok(k, v)})
        todo = [k for k in keys if k not in done]
        if not todo:
            break
        print(f"{code}: retry {len(todo)} strings")
    missing = [k for k in keys if k not in done]
    (OUT / f"{code}.json").write_text(json.dumps({k: done[k] for k in keys if k in done}, ensure_ascii=False,
                                                 indent=1), encoding="utf-8")
    print(f"{code}: {len(done)}/{len(keys)} translated, missing {missing[:5]}")
