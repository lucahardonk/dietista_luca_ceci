#!/usr/bin/env python3
"""Estrae i dati dei piani alimentari dai Markdown in ../piani e genera src/data/plans.json.

Uso: python3 scripts/parse_plans.py  (dalla cartella webapp/)
Nessun dato viene inventato: tutto proviene dai file Markdown; le kcal per alimento
sono calcolate con la tabella "Valori energetici usati" presente nei Markdown stessi.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    "luca": ROOT / "piani" / "piano_luca_2000kcal_stagionale.md",
    "cecilia": ROOT / "piani" / "piano_cecilia_1600kcal_stagionale.md",
}
OUT = Path(__file__).resolve().parents[1] / "src" / "data" / "plans.json"

MONTHS = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio",
          "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]
MEAL_KEYS = {
    "Colazione": "colazione",
    "Spuntino mattina": "spuntinoMattina",
    "Pranzo": "pranzo",
    "Spuntino pomeriggio": "spuntinoPomeriggio",
    "Cena": "cena",
}

DAY_RE = re.compile(r"^\*\*(\w+) — circa (\d+) kcal\*\*$")
MEAL_RE = re.compile(r"^- \*\*([^:]+):\*\* (.+) — (\d+) kcal\.$")
ITEM_RE = re.compile(r"^(.+?) (\d+(?:[.,]\d+)?) (g|ml)$")
SUNDAY_RE = re.compile(r"^\*\*Domenica:\*\* (.+?) \*\*Media lunedì–sabato:\*\* (\d+) kcal/giorno\.$")
SEASON_RE = re.compile(r"^Ortaggi: (.+)\. Frutta: (.+)\.$")
ROW_RE = re.compile(r"^\| (.+?) \| (\d+(?:[.,]\d+)?)(?: (g|ml))? \|$")


def parse(path: Path) -> dict:
    lines = [l.rstrip() for l in path.read_text(encoding="utf-8").splitlines()]
    plan = {"title": "", "summary": [], "notes": [], "months": [], "energy": {}}
    section = None          # titolo ### corrente
    month = week = day = None
    in_shopping = False
    buf = []

    def flush_note():
        nonlocal buf
        if section and section not in MONTHS and section != "Valori energetici usati" and buf:
            plan["notes"].append({"title": section, "paragraphs": buf})
        buf = []

    for line in lines:
        if line.startswith("### "):
            flush_note()
            section = line[4:].strip()
            if not plan["title"]:
                plan["title"] = section
                section = "__intro__"
            in_shopping = False
            if section in MONTHS:
                month = {"name": section, "vegetables": [], "fruits": [], "weeks": []}
                plan["months"].append(month)
            continue
        if line.startswith("#### Settimana "):
            week = {"id": line.split()[-1], "days": [], "shopping": [], "averageKcal": None, "sundayNote": ""}
            month["weeks"].append(week)
            in_shopping = False
            continue
        if not line.strip():
            continue

        if section == "__intro__":
            plan["summary"].append(line)
            continue
        if section == "Valori energetici usati":
            m = ROW_RE.match(line)
            if m:
                plan["energy"][m.group(1)] = float(m.group(2))
            continue
        if section not in MONTHS:
            buf.append(line)
            continue

        # --- dentro un mese ---
        m = SEASON_RE.match(line)
        if m:
            month["vegetables"] = [s.strip() for s in m.group(1).split(",")]
            month["fruits"] = [s.strip() for s in m.group(2).split(",")]
            continue
        m = DAY_RE.match(line)
        if m:
            day = {"name": m.group(1), "kcal": int(m.group(2)), "meals": {}}
            week["days"].append(day)
            continue
        m = MEAL_RE.match(line)
        if m:
            items = []
            for raw in m.group(2).split("; "):
                im = ITEM_RE.match(raw.strip())
                if not im:
                    sys.exit(f"Alimento non riconosciuto: {raw!r} in {path.name}")
                items.append({"food": im.group(1), "qty": float(im.group(2)), "unit": im.group(3)})
            day["meals"][MEAL_KEYS[m.group(1)]] = {"items": items, "kcal": int(m.group(3))}
            continue
        m = SUNDAY_RE.match(line)
        if m:
            week["sundayNote"] = m.group(1)
            week["averageKcal"] = int(m.group(2))
            continue
        if line.startswith("**Spesa congiunta"):
            in_shopping = True
            continue
        if in_shopping:
            m = ROW_RE.match(line)
            if m:
                week["shopping"].append({"food": m.group(1), "qty": float(m.group(2)), "unit": m.group(3) or "g"})
    flush_note()

    # kcal per alimento dalla tabella del Markdown
    for mo in plan["months"]:
        for wk in mo["weeks"]:
            for d in wk["days"]:
                for meal in d["meals"].values():
                    for it in meal["items"]:
                        per100 = plan["energy"].get(it["food"])
                        if per100 is None:
                            sys.exit(f"Valore energetico mancante per {it['food']} in {path.name}")
                        it["kcal"] = round(per100 * it["qty"] / 100, 1)
    return plan


def validate(plan: dict, name: str):
    assert len(plan["months"]) == 12, f"{name}: mesi {len(plan['months'])}"
    days = 0
    for mo in plan["months"]:
        assert [w["id"] for w in mo["weeks"]] == ["A", "B"], f"{name} {mo['name']}"
        for wk in mo["weeks"]:
            assert len(wk["days"]) == 6 and wk["shopping"], f"{name} {mo['name']} {wk['id']}"
            for d in wk["days"]:
                assert len(d["meals"]) == 5, f"{name} {mo['name']} {d['name']}"
                days += 1
                calc = sum(it["kcal"] for m in d["meals"].values() for it in m["items"])
                if abs(calc - d["kcal"]) > 5:
                    print(f"ATTENZIONE {name} {mo['name']} {wk['id']} {d['name']}: calcolato {calc:.1f} vs {d['kcal']}")
    assert days == 144, f"{name}: {days} giornate"


def main():
    plans = {k: parse(p) for k, p in SOURCES.items()}
    for k, p in plans.items():
        validate(p, k)
    # La lista spesa congiunta deve coincidere nei due file
    shop_diff = 0
    for ml, mc in zip(plans["luca"]["months"], plans["cecilia"]["months"]):
        for wl, wc in zip(ml["weeks"], mc["weeks"]):
            if wl["shopping"] != wc["shopping"]:
                shop_diff += 1
                print(f"ATTENZIONE: lista spesa diversa {ml['name']} {wl['id']}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(plans, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"OK: {OUT} scritto; liste spesa diverse: {shop_diff}")


if __name__ == "__main__":
    main()
