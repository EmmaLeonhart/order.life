#!/usr/bin/env python
"""
order.life FastSite Builder
Generates static HTML for all languages and pages of the Lifeism website.
Uses Jinja2 templates, outputs to site/{lang}/ directories.
"""

import csv
import datetime
import io
import math
import os
import re
import sys
import json
import shutil
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import date
from zoneinfo import ZoneInfo

# Fix Windows console encoding issues.
# Some environments default to cp1252 and will crash when printing non-Latin text.
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    except Exception:
        sys.stdout = io.TextIOWrapper(
            sys.stdout.buffer, encoding="utf-8", errors="backslashreplace"
        )
        sys.stderr = io.TextIOWrapper(
            sys.stderr.buffer, encoding="utf-8", errors="backslashreplace"
        )

SCRIPT_DIR = Path(__file__).parent
SITE_DIR = SCRIPT_DIR / "site"
SITE_TMP_DIR = SCRIPT_DIR / "site_tmp"
TEMPLATES_DIR = SCRIPT_DIR / "templates"
CONTENT_DIR = SCRIPT_DIR / "content"
EPIC_DIR = SCRIPT_DIR / "Gaiad" / "epic"
DEFAULT_LANG = "en"  # English pages live at site root (no /en/ prefix)

try:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
except ImportError:
    print("ERROR: jinja2 not found. Install with: pip install jinja2")
    sys.exit(1)

try:
    import markdown as md
except ImportError:
    md = None

from markupsafe import Markup, escape

# ── Calendar Data ──────────────────────────────────────────────────────────

MONTHS = [
    {"num": 1,  "id": "sagittarius", "symbol": "\u2650", "element": "fire"},
    {"num": 2,  "id": "capricorn",   "symbol": "\u2651", "element": "earth"},
    {"num": 3,  "id": "aquarius",    "symbol": "\u2652", "element": "air"},
    {"num": 4,  "id": "pisces",      "symbol": "\u2653", "element": "water"},
    {"num": 5,  "id": "aries",       "symbol": "\u2648", "element": "fire"},
    {"num": 6,  "id": "taurus",      "symbol": "\u2649", "element": "earth"},
    {"num": 7,  "id": "gemini",      "symbol": "\u264a", "element": "air"},
    {"num": 8,  "id": "cancer",      "symbol": "\u264b", "element": "water"},
    {"num": 9,  "id": "leo",         "symbol": "\u264c", "element": "fire"},
    {"num": 10, "id": "virgo",       "symbol": "\u264d", "element": "earth"},
    {"num": 11, "id": "libra",       "symbol": "\u264e", "element": "air"},
    {"num": 12, "id": "scorpio",     "symbol": "\u264f", "element": "water", "aliases": ["scorpius"]},
    {"num": 13, "id": "ophiuchus",   "symbol": "\u26ce", "element": "healing"},
    {"num": 14, "id": "horus",       "symbol": "𓅃", "element": "intercalary"},
]

# Map wiki month names to our IDs. It is Scorpio, not Scorpius (Emma, 2026-11-09); the old id is kept as a redirect.
WIKI_MONTH_TO_ID = {
    "Sagittarius": "sagittarius", "Capricorn": "capricorn", "Aquarius": "aquarius",
    "Pisces": "pisces", "Aries": "aries", "Taurus": "taurus", "Gemini": "gemini",
    "Cancer": "cancer", "Leo": "leo", "Virgo": "virgo", "Libra": "libra",
    "Scorpio": "scorpio", "Scorpius": "scorpio", "Ophiuchus": "ophiuchus",
    "Horus": "horus",
}

MONTH_ID_TO_WIKI = {v: k for k, v in WIKI_MONTH_TO_ID.items()}
MONTH_ID_TO_WIKI["scorpio"] = "Scorpio"

ELEMENT_THEMES = {
    "fire": {"color": "#ff6b35", "desc_key": "element_fire"},
    "earth": {"color": "#4a7c59", "desc_key": "element_earth"},
    "air": {"color": "#5b9bd5", "desc_key": "element_air"},
    "water": {"color": "#2e86ab", "desc_key": "element_water"},
    "healing": {"color": "#9b59b6", "desc_key": "element_healing"},
    "intercalary": {"color": "#8a2be2", "desc_key": "element_intercalary"},
}

MONTH_THEMES = {
    "sagittarius": (
        "Creation of the Universe",
        "The Gaiad opens with the creation of the universe — the Big Bang, the formation of stars and galaxies, "
        "the birth of Earth, and the first stirrings of life. Days 1–28 span the deepest cosmic and geological "
        "time, from the first moments of existence through the Hadean and Archean eons."
    ),
    "capricorn": (
        "The Cambrian Explosion",
        "Days 29–56 cover the sudden proliferation of complex animal life — the Cambrian explosion — "
        "when the seas filled with the ancestors of every major animal body plan alive today: "
        "trilobites, the strange creatures of the Burgess Shale, and the first nervous systems."
    ),
    "aquarius": (
        "Life Comes Ashore",
        "Days 57–84 follow life's conquest of the land — the first forests, the first four-limbed "
        "vertebrates hauling themselves out of the water, insects taking to the air, and the rise "
        "of the great coal swamps that would later power industrial civilization."
    ),
    "pisces": (
        "The Age of Dinosaurs — The Easter Month",
        "Days 85–112 cover the Triassic, Jurassic, and Cretaceous periods — the age of the dinosaurs — "
        "and the great extinction that ended them. Pisces is the Easter month: all five possible dates "
        "of Easter fall across Aquarius 28, Pisces 7, Pisces 14, Pisces 21, and Pisces 28. "
        "Pisces 14 is the historical day of the crucifixion. We celebrate with dinosaur Easter eggs, "
        "honouring the living dinosaurs — birds — and the deep time of the scripture."
    ),
    "aries": (
        "The Rise of Mammals and Early Humanity",
        "Days 113–140 trace the rise of mammals after the great extinction, the emergence of primates, "
        "and the long evolutionary journey toward modern humans: bipedalism, tool use, and the first "
        "cultures. Pentecost/Shavuot falls across five possible days spanning Aries and Taurus — "
        "Aries 21, Aries 28, Taurus 7 (canonical), Taurus 14, and Taurus 21."
    ),
    "taurus": (
        "The Dawn of Civilization",
        "Days 141–168 cover early human civilizations — the first cities, agriculture, writing, "
        "the great river cultures of Mesopotamia, Egypt, and the Indus Valley, and the Bronze Age. "
        "Taurus 7 is the canonical Pentecost/Shavuot."
    ),
    "gemini": (
        "The Ancient World",
        "Days 169–196 journey through the classical world — Greece, Rome, the Han dynasty, "
        "the spread of the world religions, and the empires that shaped the first millennium CE."
    ),
    "cancer": (
        "The Medieval World and the Americas",
        "Days 197–224 cover the medieval period and the age of exploration, culminating on "
        "Cancer 28 — the day Columbus made landfall in the Americas, linking the Old World and the New."
    ),
    "leo": (
        "The Book of Lehi — Indigenous Peoples of the Americas",
        "Days 225–252 tell the story of the indigenous peoples of the Americas, from the first "
        "crossing of Beringia through the great civilizations — Olmec, Maya, Aztec, Inca — to the "
        "early 1830s. This is the Book of Lehi, one of the most sacred narratives in the Gaiad."
    ),
    "virgo": (
        "The Early Modern World — Season of Repentance",
        "Days 253–280 cover the 1500s and 1600s: colonialism, reformation, and the reckoning with history. "
        "Virgo is the season of repentance, echoing the Jewish High Holy Days: Virgo 10 (Rosh Hashanah), "
        "the Days of Awe from Virgo 11 to 19, Virgo 20 (Yom Kippur), and Virgo 26 (Sukkot). The narrative of "
        "colonialism and repentance follows its own arc rather than being spread across all days as Easter is."
    ),
    "libra": (
        "The 18th and 19th Centuries",
        "Days 281–308 cover the 1700s and 1800s — the Enlightenment, the age of revolutions, and the "
        "Industrial Revolution. Libra opens with Harvest Day on Libra 1 and turns to the ancestors at "
        "its end: Libra 21 is the Eve of Ancestors (Halloween) and Libra 28 is Samhain."
    ),
    "scorpio": (
        "The 20th Century",
        "Days 309–336 give a whole month to the 1900s — the world wars, the end of empires, and the "
        "turning points of the century. Scorpio is also the month of thanksgiving: Shichi-go-san on "
        "Scorpio 14, US Thanksgiving on Scorpio 18 or 25, and Niiname-sai on Scorpio 21."
    ),
    "ophiuchus": (
        "The 21st Century and the Vision",
        "Days 337–364 cover the 2000s, the century we are living in, and the founding of the Order of "
        "Life itself. Ophiuchus is the living month: its chapters are revised as the century goes on. "
        "Christmas and the Dongzhi Festival fall on Ophiuchus 21. The final chapters of the Gaiad turn to "
        "prophecy and offer a vision of the world to come."
    ),
    "horus": (
        "The Intercalary Days",
        "Horus carries no Gaiad scripture — it stands apart as an intercalary period of 5–7 days "
        "modelled on the Ancient Egyptian epagomenal days. Each day honours a divine birth: "
        "Day 1 Osiris, Day 2 Horus, Day 3 Set, Day 4 Isis, Day 5 Nephthys (a Friday Sabbath). "
        "In 53-week years, Day 6 is the Saturday Sabbath and Day 7 is Sunday — New Year's Eve "
        "before Sagittarius 1 begins the cycle anew."
    ),
}

# role: Monday-Thursday are the four ordinary ("mundane") days, whose names are restored
# to the planets where a language only counts them. Friday-Sunday are the three Sabbaths,
# whose own names are kept; each has its tradition, function, letter and Gaiad figure.
# element/stem: the PROPOSED Gaian five elements (odd heavenly stems over Tuesday-Saturday,
# in the generating cycle). A proposal, not settled doctrine (Emma, 2026-10-20).
WEEKDAYS = [
    {"num": 1, "id": "monday",    "planet": "Moon",    "symbol": "☽", "role": "mundane"},
    {"num": 2, "id": "tuesday",   "planet": "Mars",    "symbol": "♂", "role": "mundane",
     "element": "wood",  "stem": "甲", "stem_reading": "jiǎ, kinoe"},
    {"num": 3, "id": "wednesday", "planet": "Mercury", "symbol": "☿", "role": "mundane",
     "element": "fire",  "stem": "丙", "stem_reading": "bǐng, hinoe"},
    {"num": 4, "id": "thursday",  "planet": "Jupiter", "symbol": "♃", "role": "mundane",
     "element": "earth", "stem": "戊", "stem_reading": "wù, tsuchinoe"},
    {"num": 5, "id": "friday",    "planet": "Venus",   "symbol": "♀", "role": "sabbath",
     "sabbath_ordinal": "first", "tradition": "Islam", "observance": "Jumuʿah",
     "function": "gathering and unification", "letter": "Alpha", "letter_symbol": "Α",
     "figure": "Aster",
     "element": "metal", "stem": "庚", "stem_reading": "gēng, kanoe"},
    {"num": 6, "id": "saturday",  "planet": "Saturn",  "symbol": "♄", "role": "sabbath",
     "sabbath_ordinal": "second", "tradition": "Judaism", "observance": "Shabbat",
     "function": "rest, growth and discipline", "letter": "Lambda", "letter_symbol": "Λ",
     "figure": "Leona",
     "element": "water", "stem": "壬", "stem_reading": "rén, mizunoe"},
    {"num": 7, "id": "sunday",    "planet": "Sun",     "symbol": "☉", "role": "sabbath",
     "sabbath_ordinal": "third", "tradition": "Christianity", "observance": "the Lord's Day",
     "function": "aspiration and the future", "letter": "Omega", "letter_symbol": "Ω",
     "figure": "Andromeda"},
]

# Localized Gregorian month names + date formatting (avoid relying on system locales)
GREGORIAN_MONTHS = {
    "en": ["January","February","March","April","May","June","July","August","September","October","November","December"],
    "fr": ["janvier","février","mars","avril","mai","juin","juillet","août","septembre","octobre","novembre","décembre"],
    "es": ["enero","febrero","marzo","abril","mayo","junio","julio","agosto","septiembre","octubre","noviembre","diciembre"],
    "ru": ["января","февраля","марта","апреля","мая","июня","июля","августа","сентября","октября","ноября","декабря"],
    "uk": ["січня","лютого","березня","квітня","травня","червня","липня","серпня","вересня","жовтня","листопада","грудня"],
    "ar": ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"],
    "hi": ["जनवरी","फ़रवरी","मार्च","अप्रैल","मई","जून","जुलाई","अगस्त","सितंबर","अक्टूबर","नवंबर","दिसंबर"],
    "ja": ["1月","2月","3月","4月","5月","6月","7月","8月","9月","10月","11月","12月"],
    "zh": ["1月","2月","3月","4月","5月","6月","7月","8月","9月","10月","11月","12月"],
}

GREGORIAN_DATE_FMT = {
    "en": "{month} {day:02d}, {year}",
    "fr": "{day:02d} {month} {year}",
    "es": "{day:02d} {month} {year}",
    "ru": "{day:02d} {month} {year}",
    "uk": "{day:02d} {month} {year}",
    "ar": "{day} {month} {year}",
    "hi": "{day} {month} {year}",
    "ja": "{year}年{month}{day}日",
    "zh": "{year}年{month}{day}日",
}


def format_gregorian(d: date, lang: str) -> str:
    months = GREGORIAN_MONTHS.get(lang) or GREGORIAN_MONTHS["en"]
    fmt = GREGORIAN_DATE_FMT.get(lang) or GREGORIAN_DATE_FMT["en"]
    month = months[d.month - 1]
    return fmt.format(year=d.year, month=month, day=d.day)


RU_MONTH_GEN = {
    "sagittarius": "Стрельца",
    "capricorn": "Козерога",
    "aquarius": "Водолея",
    "pisces": "Рыб",
    "aries": "Овна",
    "taurus": "Тельца",
    "gemini": "Близнецов",
    "cancer": "Рака",
    "leo": "Льва",
    "virgo": "Девы",
    "libra": "Весов",
    "scorpio": "Скорпиона",
    "ophiuchus": "Змееносца",
    "horus": "Хоруса",
}

UK_MONTH_GEN = {
    "sagittarius": "Стрільця",
    "capricorn": "Козорога",
    "aquarius": "Водолія",
    "pisces": "Риб",
    "aries": "Овна",
    "taurus": "Тельця",
    "gemini": "Близнюків",
    "cancer": "Рака",
    "leo": "Лева",
    "virgo": "Діви",
    "libra": "Терезів",
    "scorpio": "Скорпіона",
    "ophiuchus": "Змієносця",
    "horus": "Горуса",
}


def lang_base(lang: str) -> str:
    """Return the URL base path for a language: '' for English, '/ja' for Japanese, etc."""
    return "" if lang == DEFAULT_LANG else f"/{lang}"


def build_gaian_date_html(lang: str, t: dict, gaian_today: dict, iso_weekday: int, preferred_weekday_names: list[str]) -> str:
    """Return localized HTML for today's Gaian date (with links) in a language-shaped order."""
    weekday = preferred_weekday_names[iso_weekday - 1]
    ge = t.get("gaian_era_abbrev", "GE")
    month_id = gaian_today["month_data"]["id"]
    month_num_str = f"{gaian_today['month']:02d}"
    month_symbol = gaian_today["month_data"]["symbol"]
    weekday_symbol = WEEKDAYS[iso_weekday - 1]["symbol"]
    day = gaian_today["day"]
    year = gaian_today["year"]
    b = lang_base(lang)

    # Display month (may need genitive)
    month_nom = (t.get("months", {}) or {}).get(month_id, month_id.title())
    if lang == "ru":
        month_disp = RU_MONTH_GEN.get(month_id, month_nom)
        return (
            f"{weekday_symbol}{month_symbol} "
            f"<a href='{b}/calendar/week/{iso_weekday}/'>{weekday}</a>, "
            f"{day}-й день <a href='{b}/calendar/{month_num_str}/'>{month_disp}</a>, "
            f"<a href='{b}/calendar/12026/'>{year}</a> года "
            f"<a href='{b}/calendar/gaian-era/'>{ge}</a>"
        )
    if lang == "uk":
        month_disp = UK_MONTH_GEN.get(month_id, month_nom)
        return (
            f"{weekday_symbol}{month_symbol} "
            f"<a href='{b}/calendar/week/{iso_weekday}/'>{weekday}</a>, "
            f"{day}-й день <a href='{b}/calendar/{month_num_str}/'>{month_disp}</a>, "
            f"<a href='{b}/calendar/12026/'>{year}</a> року "
            f"<a href='{b}/calendar/gaian-era/'>{ge}</a>"
        )
    if lang == "ja":
        month_disp = month_nom
        return (
            f"{weekday_symbol}{month_symbol} "
            f"<a href='{b}/calendar/12026/'>{year}</a>"
            f"<a href='{b}/calendar/gaian-era/'>{ge}</a> "
            f"<a href='{b}/calendar/{month_num_str}/'>{month_disp}</a>"
            f"<a href='{b}/calendar/{month_num_str}/{day:02d}/'>{day}</a>日（"
            f"<a href='{b}/calendar/week/{iso_weekday}/'>{weekday}</a>）"
        )
    if lang == "zh":
        month_disp = month_nom
        return (
            f"{weekday_symbol}{month_symbol} "
            f"<a href='{b}/calendar/12026/'>{year}</a>"
            f"<a href='{b}/calendar/gaian-era/'>{ge}</a> "
            f"<a href='{b}/calendar/{month_num_str}/'>{month_disp}</a>"
            f"<a href='{b}/calendar/{month_num_str}/{day:02d}/'>{day}</a>日（"
            f"<a href='{b}/calendar/week/{iso_weekday}/'>{weekday}</a>）"
        )
    if lang == "ar":
        month_disp = month_nom
        return (
            f"{weekday_symbol}{month_symbol} "
            f"<a href='{b}/calendar/week/{iso_weekday}/'>{weekday}</a>، "
            f"<a href='{b}/calendar/{month_num_str}/{day:02d}/'>{day}</a> "
            f"<a href='{b}/calendar/{month_num_str}/'>{month_disp}</a>، "
            f"<a href='{b}/calendar/12026/'>{year}</a> "
            f"<a href='{b}/calendar/gaian-era/'>{ge}</a>"
        )

    # Default (en/es/fr/hi etc): weekday, Month day, year GE
    month_disp = month_nom
    return (
        f"{weekday_symbol}{month_symbol} "
        f"<a href='{b}/calendar/week/{iso_weekday}/'>{weekday}</a>, "
        f"<a href='{b}/calendar/{month_num_str}/'>{month_disp}</a> "
        f"<a href='{b}/calendar/{month_num_str}/{day:02d}/'>{day}</a>, "
        f"<a href='{b}/calendar/12026/'>{year}</a> "
        f"<a href='{b}/calendar/gaian-era/'>{ge}</a>"
    )


# ── Data Loading ─────────────────────────────────────────────────────────-

def load_translations():
    """Load all translation files from content/i18n/"""
    translations = {}
    i18n_dir = CONTENT_DIR / "i18n"
    for lang_file in i18n_dir.glob("*.json"):
        lang = lang_file.stem
        with open(lang_file, "r", encoding="utf-8") as f:
            translations[lang] = json.load(f)
    return translations


def load_glossary():
    """Load localized proper-noun equivalents from content/glossary.json."""
    glossary_file = CONTENT_DIR / "glossary.json"
    if not glossary_file.exists():
        return {}
    with open(glossary_file, "r", encoding="utf-8") as f:
        return json.load(f)


def load_weekday_names():
    """Load weekday names map from content/weekday-names.json."""
    fpath = CONTENT_DIR / "weekday-names.json"
    if not fpath.exists():
        return {}
    with open(fpath, "r", encoding="utf-8") as f:
        return json.load(f)


def load_chapters():
    """Load Gaiad epic chapters from Gaiad/epic/ directory.
    Returns dict of chapter_num -> (title, text, tagged) tuples: text with the tags stripped to plain names,
    tagged with the {{c|}}/{{p|}}/{{x|}} tags kept (for linking names, link_stanza()).
    """
    chapters = {}
    for i in range(1, 365):
        chapter_file = EPIC_DIR / f"chapter_{i:03d}.md"
        if chapter_file.exists():
            with open(chapter_file, "r", encoding="utf-8") as f:
                raw = f.read()
                # {{c|Name}} and the ID form {{c|453|Name}} (Gaiad/TAGS.md) both show as Name.
                clean = FN_RE.sub('', TAG_RE.sub(r'\1', raw))
                # Extract title from markdown heading and strip it from text
                title = None
                tagged = raw
                title_match = re.match(r'^#\s+(?:Chapter\s+\d+:\s*)?(.*)', clean)
                if title_match:
                    title = title_match.group(1).strip()
                    clean = clean[title_match.end():].lstrip('\n')
                    tagged_match = re.match(r'^#[^\n]*', raw)
                    tagged = raw[tagged_match.end():].lstrip('\n')
                chapters[i] = (title, clean, tagged)
    return chapters


TAG_RE = re.compile(r'\{\{[cpx]\|(?:[^}|]*\|)?([^}|]+)\}\}')
# A footnote, {{fn|plain prose}}, at the end of a verse line (Emma, 2026-10-24: "a footnote on every verse",
# visible on the site and in the PDF; unstructured, unlike the tags). Gaiad/FOOTNOTES.md has the rules.
FN_RE = re.compile(r'[ \t]*\{\{fn\|([^{}]*)\}\}')
CHAR_TAG_RE = re.compile(r'\{\{([cpx])\|(?:[^}|]*\|)?([^}|]+)\}\}')


def character_slug(name):
    """The /gaiad/characters/<slug>/ directory name for a character, as the character pages are written."""
    return re.sub(r'[^a-zA-Z0-9_-]', '', name.replace(' ', '_')).lower() or "unknown"


def link_stanza(stanza, genealogy, notes=None):
    """A tagged stanza as HTML, footnotes included: each {{fn|...}} becomes a numbered marker and its text is
    appended to notes (numbered across the whole chapter); without a notes list the footnotes are dropped."""
    out = []
    for i, part in enumerate(FN_RE.split(stanza)):
        if i % 2 == 0:
            out.append(_link_names(part, genealogy))
        elif notes is not None:
            notes.append(part.strip())
            out.append(Markup('<sup class="fn-ref" id="fnref-{0}"><a href="#fn-{0}">{0}</a></sup>').format(len(notes)))
    return Markup("").join(out)


def _link_names(stanza, genealogy):
    """A tagged stanza as HTML: each {{c|Name}} that has a character page links to it; everything else is
    plain text (the tags themselves are never changed, Gaiad/TAGS.md). A few tags run across a stanza break
    ({{p|Mediterranean / Coast}}, ch 146); their halves are dropped from the plain text, as in load_chapters()."""
    def plain(s):
        return escape(re.sub(r'\{\{[cpx]\|(?:[^}|\n]*\|)?|\}\}', '', s))
    out, pos = [], 0
    for m in CHAR_TAG_RE.finditer(stanza):
        out.append(plain(stanza[pos:m.start()]))
        name = m.group(2)
        if m.group(1) == "c" and name.strip() in genealogy:
            out.append(Markup('<a class="char-link" href="/gaiad/characters/{}/">{}</a>').format(
                character_slug(name.strip()), name))
        else:
            out.append(escape(name))
        pos = m.end()
    out.append(plain(stanza[pos:]))
    return Markup("").join(out)


def load_further_reading():
    """Load further reading Wikipedia links from Gaiad/epic/further_reading.json.
    Returns dict of chapter_num (int) -> list of {title, url} dicts.
    """
    fr_file = EPIC_DIR / "further_reading.json"
    if fr_file.exists():
        with open(fr_file, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return {int(k): v for k, v in raw.items()}
    return {}


def load_genealogy():
    """Load character genealogy data from Gaiad/genealogy/ JSON files."""
    genealogy = {}
    genealogy_dir = SCRIPT_DIR / "Gaiad" / "genealogy"
    if not genealogy_dir.exists():
        return genealogy

    for json_file in genealogy_dir.glob("*.json"):
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                char_data = json.load(f)
                # Use the character name as the key
                genealogy[char_data.get("name")] = char_data
        except Exception as e:
            print(f"  Warning: Failed to load {json_file.name}: {e}")

    return genealogy


def load_wiki_pages():
    """Load wiki page content from XML export. Returns dict of title -> wikitext."""
    wiki_pages = {}
    xml_file = SCRIPT_DIR / "lifeism+Wiki-20260209181520.xml"
    if not xml_file.exists():
        print("  Warning: Wiki XML not found, skipping wiki content")
        return wiki_pages

    tree = ET.parse(str(xml_file))
    root = tree.getroot()
    ns = {'mw': 'http://www.mediawiki.org/xml/export-0.11/'}

    for page in root.findall('.//mw:page', ns):
        title = page.find('mw:title', ns).text
        rev = page.find('.//mw:revision/mw:text', ns)
        if rev is not None and rev.text:
            wiki_pages[title] = rev.text

    return wiki_pages


# ── Fudoki Data ──────────────────────────────────────────────────────────

def load_fudoki_data():
    """Load realms JSON for the Hallowings (Fudoki) pages.

    Returns a list of dicts with keys: name, qid, and enrichment fields.
    Also loads per-realm markdown content from realms/content/{QID}.md.
    """
    json_file = SCRIPT_DIR / "realms" / "realms.json"
    if not json_file.exists():
        print("  Warning: realms/realms.json not found, skipping")
        return []
    with open(json_file, "r", encoding="utf-8") as f:
        realms = json.load(f)
    content_dir = SCRIPT_DIR / "realms" / "content"
    for realm in realms:
        realm["good_fudoki"] = realm.get("good_fudoki") is True
        md_file = content_dir / f"{realm.get('slug') or realm['qid']}.md"
        if md_file.exists():
            realm["content_md"] = md_file.read_text(encoding="utf-8").strip()
        else:
            realm["content_md"] = ""
    return realms



def load_shrine_data():
    """Load Shinto shrine coordinates from realms/shrines.csv.

    Returns a compact list of [lat, lon, label, qid] for shrines with coordinates.
    """
    csv_file = SCRIPT_DIR / "realms" / "shrines.csv"
    if not csv_file.exists():
        print("  Warning: realms/shrines.csv not found, skipping shrines")
        return []
    shrines = []
    with open(csv_file, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["lat"] and row["lon"]:
                try:
                    shrines.append([
                        round(float(row["lat"]), 5),
                        round(float(row["lon"]), 5),
                        row["label"],
                        row["qid"],
                    ])
                except ValueError:
                    pass
    return shrines


def extract_wiki_overview(wikitext):
    """Extract the == Overview == section from wikitext and do basic cleanup."""
    lines = wikitext.split('\n')
    in_overview = False
    overview_lines = []
    for line in lines:
        if line.strip().startswith('== Overview =='):
            in_overview = True
            continue
        if in_overview:
            # Stop at next level-2 heading
            if line.strip().startswith('== ') and not line.strip().startswith('=== '):
                break
            overview_lines.append(line)

    text = '\n'.join(overview_lines).strip()
    if not text:
        return None
    return wiki_to_html(text)


def extract_wiki_intro(wikitext):
    """Extract the intro paragraph (before first ==) from wikitext."""
    lines = wikitext.split('\n')
    intro_lines = []
    for line in lines:
        if line.strip().startswith('=='):
            break
        # Skip templates and categories
        if line.strip().startswith('{{') or line.strip().startswith('[[Category:'):
            continue
        if line.strip().startswith('{{DEFAULTSORT'):
            continue
        if line.strip():
            intro_lines.append(line)
    text = '\n'.join(intro_lines).strip()
    if not text:
        return None
    return wiki_to_html(text)


def wiki_to_html(text):
    """Very basic wikitext to HTML conversion."""
    # Remove templates like {{q|Q123}}
    text = re.sub(r'\{\{[^}]*\}\}', '', text)
    # Convert [[link|display]] and [[link]]
    text = re.sub(r'\[\[([^|\]]+)\|([^\]]+)\]\]', r'\2', text)
    text = re.sub(r'\[\[([^\]]+)\]\]', r'\1', text)
    # Bold
    text = re.sub(r"'''(.*?)'''", r'<strong>\1</strong>', text)
    # Italic
    text = re.sub(r"''(.*?)''", r'<em>\1</em>', text)
    # H3
    text = re.sub(r'^===\s*(.+?)\s*===$', r'<h3>\1</h3>', text, flags=re.MULTILINE)
    # Wiki tables -> simplified HTML
    text = re.sub(r'\{\|[^\n]*\n', '<table class="wiki-table">\n', text)
    text = text.replace('|}', '</table>')
    text = re.sub(r'^\!\s*(.+)$', r'<th>\1</th>', text, flags=re.MULTILINE)
    text = re.sub(r'^\|\-\s*$', '', text, flags=re.MULTILINE)
    text = re.sub(r"^\|\s*(.+)$", r'<td>\1</td>', text, flags=re.MULTILINE)
    # Wrap consecutive th/td in tr
    lines = text.split('\n')
    result = []
    in_row = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith('<th>') or stripped.startswith('<td>'):
            if not in_row:
                result.append('<tr>')
                in_row = True
            result.append(line)
        else:
            if in_row:
                result.append('</tr>')
                in_row = False
            result.append(line)
    if in_row:
        result.append('</tr>')
    text = '\n'.join(result)
    # Paragraphs: double newlines
    text = re.sub(r'\n\n+', '</p><p>', text)
    if not text.startswith('<'):
        text = '<p>' + text + '</p>'
    # Clean up empty paragraphs
    text = re.sub(r'<p>\s*</p>', '', text)
    return text


# ── Gaian Date Computation ─────────────────────────────────────────────────

def iso_week_info(d):
    iso_cal = d.isocalendar()
    return iso_cal[0], iso_cal[1], iso_cal[2]


SITE_TIME_ZONE = "America/Los_Angeles"


def site_today():
    """The site's day: the date in Pacific time, not the build runner's UTC. Pages built from it are only
    the no-JS fallback, since GitHub runs the midnight rebuild hours late; the browser works out today
    itself (pacificToday in static/js/gaian-calendar.js)."""
    return datetime.datetime.now(ZoneInfo(SITE_TIME_ZONE)).date()


def gregorian_to_gaian(d):
    iso_year, week, day_of_week = iso_week_info(d)
    month_index = (week - 1) // 4
    week_in_month = (week - 1) % 4
    month = month_index + 1
    day = week_in_month * 7 + day_of_week
    return {
        "year": iso_year + 10000,
        "month": month,
        "day": day,
        "month_data": MONTHS[month - 1] if month <= 14 else MONTHS[0],
    }


def day_of_year(month_num, day_in_month):
    if month_num <= 13:
        return (month_num - 1) * 28 + day_in_month
    else:
        return 364 + day_in_month


# ── iCal Generation ───────────────────────────────────────────────────────

def _easter_gregorian(year):
    """Easter Sunday via Meeus-Jones-Butcher anonymous Gregorian algorithm."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return datetime.date(year, month, day)


def _gaian_day_to_greg(gaian_year, month_num, day_num):
    """Convert a Gaian year/month/day to a Gregorian datetime.date."""
    iso_year = gaian_year - 10000
    jan4 = datetime.date(iso_year, 1, 4)
    week1_start = jan4 - datetime.timedelta(days=jan4.isoweekday() - 1)
    offset = ((month_num - 1) * 28 + day_num - 1) if month_num <= 13 \
             else (364 + day_num - 1)
    return week1_start + datetime.timedelta(days=offset)


def _is_gaian_leap(gaian_year):
    """True if the Gaian year has 53 ISO weeks (includes Horus month)."""
    iso_year = gaian_year - 10000
    dec28 = datetime.date(iso_year, 12, 28)
    dow = dec28.isoweekday()
    thu = dec28 + datetime.timedelta(days=4 - dow)
    jan1 = datetime.date(thu.year, 1, 1)
    return ((thu - jan1).days + 7) // 7 == 53


def _neighbor_day(month_num, day, step, t):
    """The previous or next day of the perpetual calendar, across months, as (month_num, day, name).

    The year is a cycle (Emma, 2026-10-13: "the final chapter wraps around to the first chapter"):
    Ophiuchus 28 is followed by Sagittarius 1, and Sagittarius 1 is preceded by Ophiuchus 28. The
    seven Horus days (month 14, leap years only) sit between Ophiuchus 28 and Sagittarius 1 on their
    own pages: Horus 1 follows from Ophiuchus 28 backwards, Horus 7 leads to Sagittarius 1.
    """
    length = 7 if month_num == 14 else 28
    d, mn = day + step, month_num
    if d < 1:
        mn = 13 if month_num in (1, 14) else month_num - 1
        d = 28
    elif d > length:
        mn = 1 if month_num in (13, 14) else month_num + 1
        d = 1
    mid = next(x["id"] for x in MONTHS if x["num"] == mn)
    return (mn, d, t["months"].get(mid, mid.title()))


def _ical_fold(line):
    """Fold an iCal line at 75 octets with CRLF + space continuation."""
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line + "\r\n"
    chunks, pos, first = [], 0, True
    while pos < len(encoded):
        end = min(pos + (75 if first else 74), len(encoded))
        # Never split inside a multi-byte character (emoji, accents): back up to a lead byte
        while end < len(encoded) and (encoded[end] & 0xC0) == 0x80:
            end -= 1
        chunks.append(encoded[pos:end].decode("utf-8"))
        pos = end
        first = False
    return "\r\n ".join(chunks) + "\r\n"


def _ical_text(value):
    """Escape an iCal TEXT value (RFC 5545 3.3.11): backslash, semicolon, comma, newline."""
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


# RFC 5545 requires DTSTAMP on every VEVENT; strict clients (Outlook) drop events without it.
_ICAL_DTSTAMP = f"DTSTAMP:{datetime.datetime.now(datetime.timezone.utc):%Y%m%dT%H%M%SZ}"


def _ical_built_on():
    """The last line of every iCal description: the Gaian date the feed was built, so Emma can read when her calendar
    last synced (Emma, 2026-11-10: "Add 'ical built on (Gaian date)' as a simple indicator ... at the end of every
    description")."""
    g = gregorian_to_gaian(site_today())
    name = "Horus" if g["month"] > 13 else MONTHS[g["month"] - 1]["id"].capitalize()
    return f"\U0001F504 iCal built on {name} {g['day']}, {g['year']} GE"


def _ical_desc(description):
    """An escaped DESCRIPTION value with the built-on line at the end."""
    return _ical_text(f"{description}\n{_ical_built_on()}")


def _vevent(dtstart, summary, description, uid):
    """Return a complete VEVENT block string (CRLF line endings)."""
    dtend = dtstart + datetime.timedelta(days=1)
    desc_esc = _ical_desc(description)
    lines = [
        "BEGIN:VEVENT",
        f"DTSTART;VALUE=DATE:{dtstart:%Y%m%d}",
        f"DTEND;VALUE=DATE:{dtend:%Y%m%d}",
        f"SUMMARY:{_ical_text(summary)}",
        f"DESCRIPTION:{desc_esc}",
        _ICAL_DTSTAMP,
        f"UID:{uid}",
        "END:VEVENT",
    ]
    return "".join(_ical_fold(l) for l in lines)


# Load holiday and day-note data from the editable JSON file.
_GAIAN_DAYS = json.loads((CONTENT_DIR / "gaian_days.json").read_text(encoding="utf-8"))
# Each month's sign tied to its book of the Gaiad (Emma, 2026-11-10), shown on the month pages.
_MONTH_SIGNS = json.loads((CONTENT_DIR / "month_signs.json").read_text(encoding="utf-8"))

# Emma's ancestors' births and deaths keyed by Gaian day of the year (365-371 = Horus 1-7).
# Generated by scripts/build_ancestor_days.py from her FamilySearch ancestry; do not edit by hand.
_ANCESTOR_DAYS = json.loads((CONTENT_DIR / "ancestor_days.json").read_text(encoding="utf-8"))["days"]


def _ancestor_doy(month_num, day_num):
    """Gaian day of the year for the ancestor pages: 1-364, then 365-371 for Horus 1-7."""
    return (month_num - 1) * 28 + day_num if month_num <= 13 else 364 + day_num


def _ancestor_lines(month_num, day_num, names=True):
    """iCal lines for a day: the /ancestors/<day>/ link, then (with names) one line per birth and per death."""
    doy = _ancestor_doy(month_num, day_num)
    day = _ANCESTOR_DAYS.get(str(doy), {})
    lines = [f"\U0001F333 ancestors: https://order.life/ancestors/{doy}/"]
    if not names:
        return lines
    lines += [f"\U0001F331 Born: {e['name']} ({_ancestor_when(e)})" for e in day.get("births", [])]
    lines += [f"\U0001F940 Died: {e['name']} ({_ancestor_when(e)})" for e in day.get("deaths", [])]
    return lines


def _ancestor_when(e):
    """The Gaian year only (Emma, 2026-10-17: the iCal was too large to sync; "Just have the Gaian dates ...
    Just the Gaian years. No, not the Gregorian years, not the other stuff like that"). The day and month are
    the event's own day, so only the year is new information."""
    m = re.search(r"(\d+) GE", e.get("gaian") or "")
    if m:
        return f"{m.group(1)} GE"
    y = re.match(r"-?\d+", e.get("date") or "")
    return f"{int(y.group(0)) + 10000} GE" if y else ""

def _holiday_summary_with_emoji(h, lang="en"):
    """Return localized holiday summary prefixed with its emoji (if present)."""
    if not h:
        return ""
    key_lang = f"summary_{lang}"
    summary = h.get(key_lang) if lang and lang != "en" else h.get("summary")
    summary = summary or h.get("summary", "")
    emoji = h.get("emoji", "")
    if emoji and summary and not summary.startswith(emoji):
        return f"{emoji} {summary}"
    return summary

# (month_num, day_num, summary, url-slug) — months 1-13 only
_ICAL_FIXED = [
    (h["month"], h["day"], _holiday_summary_with_emoji(h), h.get("slug", f"{h['month']}-{h['day']}"))
    for h in _GAIAN_DAYS["holidays"]
    if h["month"] != 14 and h.get("summary")
]

# (day_num, summary) — month 14 (Horus) only, used only in leap years
_ICAL_HORUS = [
    (h["day"], _holiday_summary_with_emoji(h))
    for h in _GAIAN_DAYS["holidays"]
    if h["month"] == 14 and h.get("summary")
]

_ICAL_CHRISTIAN_OFFSETS = [
    (-46, "\U0001F56F\uFE0F Ash Wednesday",  "ash-wednesday"),
    (-7,  "\U0001F33F Palm Sunday",          "palm-sunday"),
    (-2,  "\u271D\uFE0F Good Friday",        "good-friday"),
    (-1,  "\U0001F56F\uFE0F Holy Saturday",  "holy-saturday"),
    (0,   "\U0001F305 Easter Sunday",        "easter"),
    (39,  "\u2601\uFE0F Ascension Thursday", "ascension"),
    (49,  "\U0001F54A\uFE0F Pentecost",      "pentecost"),
]

# Japanese names for Christian calendar events (slug → Japanese summary)
_CHRISTIAN_NAMES_JA = {
    "ash-wednesday": "\U0001F56F\uFE0F \u7070\u306E\u6C34\u66DC\u65E5",
    "palm-sunday":   "\U0001F33F \u679D\u306E\u4E3B\u65E5",
    "good-friday":   "\u271D\uFE0F \u8056\u91D1\u66DC\u65E5",
    "holy-saturday": "\U0001F56F\uFE0F \u8056\u571F\u66DC\u65E5",
    "easter":        "\U0001F305 \u5FA9\u6D3B\u796D",
    "ascension":     "\u2601\uFE0F \u6607\u5929\u796D",
    "pentecost":     "\U0001F54A\uFE0F \u8056\u970A\u964D\u81E8\u796D",
}

# Japanese display names for Gaian months
_MONTH_NAMES_JA = {
    "sagittarius": "射手座",
    "capricorn":   "山羊座",
    "aquarius":    "水瓶座",
    "pisces":      "魚座",
    "aries":       "牡羊座",
    "taurus":      "牡牛座",
    "gemini":      "双子座",
    "cancer":      "蟹座",
    "leo":         "獅子座",
    "virgo":       "乙女座",
    "libra":       "天秤座",
    "scorpio":     "蠍座",
    "ophiuchus":   "蛇遣座",
    "horus":       "ホルス月",
}


def _vevent_span(dtstart, dtend_excl, summary, description, uid):
    """Multi-day all-day spanning event (e.g. Lent, Eastertide)."""
    desc_esc = _ical_desc(description)
    lines = [
        "BEGIN:VEVENT",
        f"DTSTART;VALUE=DATE:{dtstart:%Y%m%d}",
        f"DTEND;VALUE=DATE:{dtend_excl:%Y%m%d}",
        f"SUMMARY:{_ical_text(summary)}",
        f"DESCRIPTION:{desc_esc}",
        _ICAL_DTSTAMP,
        f"UID:{uid}",
        "END:VEVENT",
    ]
    return "".join(_ical_fold(l) for l in lines)


def _fmt_greg(d):
    """Format date as '5 April 2026' (no leading zero)."""
    return f"{d.day} {d.strftime('%B %Y')}"


# Custom extra notes appended to gaian_day_description() for specific days.
# Edit content/gaian_days.json — add a "note" field to any holiday entry.
_CUSTOM_DAY_NOTES = {
    (h["month"], h["day"]): h["note"]
    for h in _GAIAN_DAYS["holidays"]
    if "note" in h
}

# Chapter summaries keyed by day-of-year integer (1–364).
# Edit content/gaian_days.json — add/edit the "chapter_summaries" object.
_CHAPTER_SUMMARIES = {
    int(k): v
    for k, v in _GAIAN_DAYS.get("chapter_summaries", {}).items()
}

# Gregorian extensions keyed by (month, day) — links Gaian holidays to their
# Gregorian counterparts. Each entry is a list of dicts with keys:
#   name, greg_month, greg_day, and optionally qid.
_GAIAN_EXTENSIONS = {
    (h["month"], h["day"]): h["extensions"]
    for h in _GAIAN_DAYS["holidays"]
    if "extensions" in h
}

# Holiday info keyed by (month, day) — for day pages to show the holiday name.
_GAIAN_HOLIDAY_INFO = {
    (h["month"], h["day"]): {
        "summary": h["summary"],
        "emoji": h.get("emoji", ""),
    }
    for h in _GAIAN_DAYS["holidays"]
    if h.get("summary")
}


def _ordinal(n):
    """Return '1st', '2nd', '3rd', '4th', etc."""
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# ── Islamic calendar (module-level) ──────────────────────────────────────────
# Primary: hijridate (Umm al-Qura calendar, Saudi Arabia official calendar).
#   Supported range: Hijri 1343–1500 AH ≈ Gregorian 1924–2077 CE.
# Fallback: pure tabular algorithm for years outside hijridate's range.
# Either way, dates are approximate (±1–2 days from regional moon sighting).

from hijridate import Hijri as HijriDate

_HIJRIDATE_H_MIN = 1343
_HIJRIDATE_H_MAX = 1500


def _tabular_to_date(y, m, d):
    """Tabular Islamic calendar (astronomical epoch) → datetime.date."""
    jdn = (d
           + math.ceil(29.5 * (m - 1))
           + (y - 1) * 354
           + (11 * y + 3) // 30
           + 1948438)
    a = jdn + 32044
    b = (4 * a + 3) // 146097
    c = a - (146097 * b) // 4
    dd = (4 * c + 3) // 1461
    e = c - (1461 * dd) // 4
    mm = (5 * e + 2) // 153
    day_ = e - (153 * mm + 2) // 5 + 1
    month_ = mm + 3 - 12 * (mm // 10)
    year_ = 100 * b + dd - 4800 + mm // 10
    return datetime.date(year_, month_, day_)


def _hijri_event(h, hijri_month, hijri_day):
    """Convert a Hijri date to datetime.date, using hijridate or tabular."""
    if _HIJRIDATE_H_MIN <= h <= _HIJRIDATE_H_MAX:
        g = HijriDate(h, hijri_month, hijri_day).to_gregorian()
        return datetime.date(g.year, g.month, g.day)
    return _tabular_to_date(h, hijri_month, hijri_day)


def _islamic_events_for_year(g_year):
    """Return (ram, fitr, adha) as datetime.date objects for g_year, or Nones."""
    h_approx = int((g_year - 622) * 1.030685)
    for h in range(h_approx - 1, h_approx + 2):
        if h < 1:
            continue
        ram = _hijri_event(h, 9, 1)
        if ram.year == g_year:
            fitr = _hijri_event(h, 10, 1)
            adha = _hijri_event(h, 12, 10)
            return ram, fitr, adha
    return None, None, None


def _islamic_friday_observances(gaian_year):
    """Return dict mapping (month_num, day_num) → list of observance labels for Islamic Fridays.

    Computes:
      - Fitr Friday: the Friday on or after Eid al-Fitr (or Eid itself if Friday)
      - Adha Friday: the Friday on or after Eid al-Adha (or Eid itself if Friday)
      - 1st–4th Ramadan Friday: the four Fridays before Eid al-Fitr
    """
    iso_year = gaian_year - 10000
    result = {}

    # Check adjacent Gregorian years because Islamic calendar can span year boundaries
    for gy in [iso_year - 1, iso_year, iso_year + 1]:
        try:
            ram, fitr, adha = _islamic_events_for_year(gy)
        except Exception:
            continue
        if not ram:
            continue

        # Fitr Friday: Friday on or after Eid al-Fitr
        days_to_fri = (4 - fitr.weekday()) % 7  # weekday(): 0=Mon, 4=Fri
        fitr_friday = fitr + datetime.timedelta(days=days_to_fri)

        # Adha Friday: Friday on or after Eid al-Adha
        days_to_fri = (4 - adha.weekday()) % 7
        adha_friday = adha + datetime.timedelta(days=days_to_fri)

        # 4 Fridays before Eid al-Fitr (during Ramadan)
        ramadan_fridays = []
        d = fitr - datetime.timedelta(days=1)  # start day before Fitr
        while len(ramadan_fridays) < 4:
            if d.weekday() == 4:  # Friday
                ramadan_fridays.append(d)
            d -= datetime.timedelta(days=1)
        ramadan_fridays.reverse()  # oldest first: 1st, 2nd, 3rd, 4th

        # Collect all with labels
        entries = [
            ("🕌 Fitr Friday", fitr_friday),
            ("🕋 Adha Friday", adha_friday),
        ]
        _ORD = {0: "1st", 1: "2nd", 2: "3rd", 3: "4th"}
        for i, rf in enumerate(ramadan_fridays):
            entries.append((f"\u262A\uFE0F {_ORD[i]} Ramadan Friday", rf))

        # Convert to Gaian dates and keep only those in our target year
        for label, greg_date in entries:
            gaian = gregorian_to_gaian(greg_date)
            if gaian["year"] == gaian_year:
                key = (gaian["month"], gaian["day"])
                if key not in result:
                    result[key] = []
                result[key].append(label)

    return result


def _floating_holidays_for_year(gaian_year):
    """Return dict mapping (month_num, day_num) → list of holiday dicts for a Gaian year.

    Each holiday dict has keys: summary, emoji.
    Covers: Christian calendar (Easter, Lent days, etc.), Islamic Friday observances,
    and Islamic seasons (Ramadan, Eid al-Fitr, Eid al-Adha).
    """
    iso_year = gaian_year - 10000
    result = {}

    def _add(month_num, day_num, summary, emoji=""):
        key = (month_num, day_num)
        if key not in result:
            result[key] = []
        result[key].append({"summary": summary, "emoji": emoji})

    # ── Christian floating holidays ──
    try:
        easter = _easter_gregorian(iso_year)
        for (offset, summary, _slug) in _ICAL_CHRISTIAN_OFFSETS:
            gd = easter + datetime.timedelta(days=offset)
            gaian = gregorian_to_gaian(gd)
            if gaian["year"] == gaian_year:
                _add(gaian["month"], gaian["day"], summary, "")

        # Season markers: Lent (Ash Wed through Holy Saturday) and Eastertide (Easter Monday through Pentecost)
        ash_wed = easter - datetime.timedelta(days=46)
        pentecost = easter + datetime.timedelta(days=49)
        easter_monday = easter + datetime.timedelta(days=1)
        specific_christian = {easter + datetime.timedelta(days=o)
                              for (o, _, _) in _ICAL_CHRISTIAN_OFFSETS}

        d = ash_wed
        while d <= pentecost:
            if d not in specific_christian:
                gaian = gregorian_to_gaian(d)
                if gaian["year"] == gaian_year:
                    if ash_wed <= d < easter:
                        _add(gaian["month"], gaian["day"],
                             "\U0001F56F\uFE0F Season of Lent", "")
                    elif easter_monday <= d <= pentecost:
                        _add(gaian["month"], gaian["day"],
                             "\U0001F305 Eastertide", "")
            d += datetime.timedelta(days=1)
    except Exception:
        pass

    # ── Islamic Friday observances ──
    islamic_fridays = _islamic_friday_observances(gaian_year)
    for key, labels in islamic_fridays.items():
        for label in labels:
            _add(key[0], key[1], label, "")

    # ── Islamic seasons (Ramadan, Eid al-Fitr, Eid al-Adha) ──
    for gy in [iso_year - 1, iso_year, iso_year + 1]:
        try:
            ram, fitr, adha = _islamic_events_for_year(gy)
        except Exception:
            continue
        if not ram:
            continue

        # Ramadan span
        d = ram
        while d < fitr:
            gaian = gregorian_to_gaian(d)
            if gaian["year"] == gaian_year:
                if d == ram:
                    _add(gaian["month"], gaian["day"],
                         "\u262A\uFE0F Beginning of Ramadan", "")
                else:
                    _add(gaian["month"], gaian["day"],
                         "\u262A\uFE0F Ramadan", "")
            d += datetime.timedelta(days=1)

        # Eid al-Fitr
        gaian = gregorian_to_gaian(fitr)
        if gaian["year"] == gaian_year:
            _add(gaian["month"], gaian["day"],
                 "\u262A\uFE0F Eid al-Fitr", "")

        # Eid al-Adha
        gaian = gregorian_to_gaian(adha)
        if gaian["year"] == gaian_year:
            _add(gaian["month"], gaian["day"],
                 "\u262A\uFE0F Eid al-Adha", "")

    return result


def _ramadan_start(g_year):
    """Return approximate 1 Ramadan as datetime.date for a Gregorian year.

    Uses the tabular Hijri calendar (same algorithm as build_festival_data).
    May differ by ±1–2 days from announced dates.
    """
    h_approx = int((g_year - 622) * 1.030685)
    for h in range(h_approx - 1, h_approx + 2):
        if h < 1:
            continue
        # Tabular Hijri 1 Ramadan (month 9, day 1) → JDN
        jdn = (1
               + math.ceil(29.5 * 8)      # 8 full months before Ramadan
               + (h - 1) * 354
               + (11 * h + 3) // 30
               + 1948438)
        a = jdn + 32044
        b = (4 * a + 3) // 146097
        c = a - (146097 * b) // 4
        d = (4 * c + 3) // 1461
        e = c - (1461 * d) // 4
        mm = (5 * e + 2) // 153
        day   = e - (153 * mm + 2) // 5 + 1
        month = mm + 3 - 12 * (mm // 10)
        year  = 100 * b + d - 4800 + mm // 10
        try:
            gd = datetime.date(year, month, day)
            if gd.year == g_year:
                return gd
        except Exception:
            continue
    return None


def gaian_day_description(gaian_year, month_num, day_num):
    """Return a Markdown description for a Gaian calendar day.

    Format:
      {Month} {day}, {year} GE is the {ordinal} day of {year} GE.
      [It is an auspicious combination of X, Y, and Z.]
      [On this day we read [chapter N](https://order.life/en/gaiad/NNN/).]
    """
    m = MONTHS[month_num - 1]
    month_disp = m["id"].capitalize()

    # Weekday: Gaian calendar is perpetual — (day_num - 1) % 7 gives 0=Mon … 6=Sun
    # TODO: replace with GaianCalendar library when available
    _WD_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    weekday_name = _WD_NAMES[(day_num - 1) % 7]

    try:
        gd = _gaian_day_to_greg(gaian_year, month_num, day_num)
    except Exception:
        return ""

    iso_year = gaian_year - 10000

    # Line 1: the day, with the Gaian and Gregorian dates side by side
    greg = f"{gd.day} {gd:%B %Y}"
    if month_num <= 13:
        chapter = (month_num - 1) * 28 + day_num
        intro = (f"\U0001F4C5 {weekday_name}, {month_disp} {day_num}, {gaian_year} GE "
                 f"({_ordinal(chapter)} day) · {greg}")
    else:
        chapter = None
        intro = (f"\U0001F4C5 {weekday_name}, Horus {day_num}, {gaian_year} GE "
                 f"(intercalary) · {greg}")
    # Fridays to Sundays are the three Sabbaths; Friday's begins with the 5pm candle lighting
    # Each Sabbath with its letter, figure, function and tradition (WEEKDAYS; Emma, 2026-10-12 and 2026-10-20), and
    # her words "On Friday I'm a Muslim, Saturday a Jew, Sunday a Christian" (Emma, 2026-11-10: "more texture").
    sabbath = {"Friday": ("\U0001F56F️ The first Sabbath: Alpha (Α), Aster's day, gathering and unification. "
                          "On Friday I'm a Muslim: \U0001F54C Jummah at 1pm; candles at 5pm Vancouver time begin the three Sabbaths"),
               "Saturday": ("\U0001F54A️ The second Sabbath: Lambda (Λ), Leona's day, rest, growth and discipline. "
                            "On Saturday a Jew: Shabbat"),
               "Sunday": ("☀️ The third Sabbath: Omega (Ω), Andromeda's day, aspiration and the future. "
                          "On Sunday a Christian: the Lord's Day")}.get(weekday_name, "")

    # Collect notable events/seasons on this day
    notable = []

    # Fixed holidays
    for (mn, dn, summary, _slug) in _ICAL_FIXED:
        if mn == month_num and dn == day_num:
            notable.append(summary)

    # Horus days
    if month_num == 14:
        for (dn, summary) in _ICAL_HORUS:
            if dn == day_num:
                notable.append(summary)

    # Christian season
    try:
        easter   = _easter_gregorian(iso_year)
        ash_wed  = easter - datetime.timedelta(days=46)
        pentecost = easter + datetime.timedelta(days=49)

        for (offset, summary, _slug) in _ICAL_CHRISTIAN_OFFSETS:
            if gd == easter + datetime.timedelta(days=offset):
                notable.append(summary)

        # Season context (if not already a specific feast day)
        easter_monday = easter + datetime.timedelta(days=1)
        specific_christian = {easter + datetime.timedelta(days=o)
                              for (o, _, _) in _ICAL_CHRISTIAN_OFFSETS}
        if ash_wed <= gd < easter and gd not in specific_christian:
            notable.append("\U0001F56F\uFE0F the Season of Lent")
        elif easter_monday <= gd <= pentecost and gd not in specific_christian:
            notable.append("\U0001F305 Eastertide")
    except Exception:
        pass

    # Ramadan
    try:
        ram_start = _ramadan_start(iso_year)
        if ram_start:
            ram_end = ram_start + datetime.timedelta(days=29)
            if gd == ram_start:
                notable.append("the beginning of Ramadan")
            elif ram_start < gd <= ram_end:
                notable.append("Ramadan")
    except Exception:
        pass

    # Islamic Friday observances (Fitr Friday, Adha Friday, Ramadan Fridays)
    try:
        obs_map = _islamic_friday_observances(gaian_year)
        for obs_label in obs_map.get((month_num, day_num), []):
            notable.append(obs_label)
    except Exception:
        pass

    # Line 2: what the day marks
    auspicious = ("✨ " + " · ".join(notable)) if notable else ""

    # Gaiad reading link: a short labelled line at the end
    if chapter and chapter <= 364:
        reading = f"\U0001F4D6 reading: https://order.life/gaiad/{chapter:03d}/"
    else:
        reading = ""

    custom = _CUSTOM_DAY_NOTES.get((month_num, day_num), "")
    # The chapter's own summary (content/gaian_days.json "chapter_summaries"). Where there is one,
    # the older sentences in the day note that half-describe the chapter are dropped, so the
    # description does not say it twice.
    summary = _CHAPTER_SUMMARIES.get(chapter, "") if chapter else ""
    if summary:
        custom = _strip_chapter_sentences(custom)
        title = _chapter_title(chapter)
        summary = f"\U0001F4DC Gaiad {chapter}{', ' + title if title else ''}: {summary}"
    return "\n".join(p for p in [intro, sabbath, auspicious, custom, summary, reading] if p)


_CHAPTER_TITLE_CACHE = {}


def _chapter_title(chapter):
    """A chapter's title from its heading ("# Chapter 299: The Gate and the Glory"), or "" if it has none."""
    if chapter not in _CHAPTER_TITLE_CACHE:
        title = ""
        path = EPIC_DIR / f"chapter_{chapter:03d}.md"
        if path.exists():
            first = path.read_text(encoding="utf-8").split("\n", 1)[0]
            m = re.match(r'^#\s+(?:Chapter\s+\d+:\s*)?(.*)', TAG_RE.sub(r'\1', first))
            title = m.group(1).strip() if m else ""
        _CHAPTER_TITLE_CACHE[chapter] = title
    return _CHAPTER_TITLE_CACHE[chapter]


_CHAPTER_SENTENCE_RE = re.compile(
    r"[^.]*(?:\b[Cc]hapter \d+ of the Gaiad is read|\bwe read chapter \d+|"
    r"\bis the \d+(?:st|nd|rd|th) day of the Gaian year)[^.]*\.?\s*")


def _strip_chapter_sentences(note):
    """Drop the sentences of a day note that only name the day or half-describe its chapter."""
    return " ".join(_CHAPTER_SENTENCE_RE.sub(" ", note or "").split())


def _ical_year_holidays(gy, month_display, lang="en"):
    """Return list of (date, vevent_str) for all holiday events in a Gaian year."""
    events = []
    is_leap = _is_gaian_leap(gy)
    iso_year = gy - 10000

    def _localized(h):
        """Return localized holiday summary with emoji prefix."""
        return _holiday_summary_with_emoji(h, lang=lang)

    def _build_desc(gaian_label, h_obj):
        """Build iCal DESCRIPTION: Gaian date label + note if present."""
        note = h_obj.get("note", "") if h_obj else ""
        return f"{gaian_label}\n{note}".strip() if note else gaian_label

    for (mn, dn, _summary_en, slug) in _ICAL_FIXED:
        # Look up the full holiday object to get localized summary and note
        h_obj = next((h for h in _GAIAN_DAYS["holidays"]
                      if h["month"] == mn and h["day"] == dn and h.get("slug") == slug), None)
        summary = (_localized(h_obj) if h_obj else _summary_en)
        try:
            gd = _gaian_day_to_greg(gy, mn, dn)
        except Exception:
            continue
        desc = _build_desc(f"Gaian date: {month_display[mn]} {dn}, {gy} GE", h_obj)
        uid  = f"gaian-{gy}-{mn:02d}-{dn:02d}-{slug}@order.life"
        events.append((gd, _vevent(gd, summary, desc, uid)))

    if is_leap:
        for h in _GAIAN_DAYS["holidays"]:
            if h.get("month") != 14 or not h.get("summary"):
                continue
            dn = h["day"]
            summary = _localized(h)
            try:
                gd = _gaian_day_to_greg(gy, 14, dn)
            except Exception:
                continue
            desc = _build_desc(f"Gaian date: Horus {dn}, {gy} GE (intercalary)", h)
            uid  = f"gaian-{gy}-14-{dn:02d}-horus@order.life"
            events.append((gd, _vevent(gd, summary, desc, uid)))
    else:
        # In non-leap years the Horus month doesn't exist; holidays marked with
        # non_leap_fallback move to an alternative Gaian date (typically Ophiuchus 28).
        for h in _GAIAN_DAYS["holidays"]:
            if h.get("month") != 14 or "non_leap_fallback" not in h:
                continue
            fb = h["non_leap_fallback"]
            summary = _localized(h)
            try:
                gd = _gaian_day_to_greg(gy, fb["month"], fb["day"])
            except Exception:
                continue
            mname = month_display.get(fb["month"], f"Month{fb['month']}")
            desc = _build_desc(f"Gaian date: {mname} {fb['day']}, {gy} GE", h)
            slug = h.get("slug", f"{fb['month']}-{fb['day']}")
            uid  = f"gaian-{gy}-{fb['month']:02d}-{fb['day']:02d}-{slug}@order.life"
            events.append((gd, _vevent(gd, summary, desc, uid)))

    try:
        easter = _easter_gregorian(iso_year)
        for (offset, summary_en, slug) in _ICAL_CHRISTIAN_OFFSETS:
            summary = (_CHRISTIAN_NAMES_JA.get(slug, summary_en) if lang == "ja" else summary_en)
            gd = easter + datetime.timedelta(days=offset)
            gaian = gregorian_to_gaian(gd)
            mname = month_display.get(gaian["month"], f"Month{gaian['month']}")
            desc = (f"{summary_en}, {_fmt_greg(gd)}. "
                    f"Gaian date: {mname} {gaian['day']}, {gy} GE")
            uid  = f"gaian-{gy}-christian-{slug}@order.life"
            events.append((gd, _vevent(gd, summary, desc, uid)))
    except Exception:
        pass

    # Islamic Friday observances (Fitr Friday, Adha Friday, Ramadan Fridays)
    try:
        islamic_fridays = _islamic_friday_observances(gy)
        for (mn, dn), labels in islamic_fridays.items():
            for label in labels:
                try:
                    gd = _gaian_day_to_greg(gy, mn, dn)
                except Exception:
                    continue
                mname = month_display.get(mn, f"Month{mn}")
                desc = (f"{label}, {_fmt_greg(gd)}. "
                        f"Gaian date: {mname} {dn}, {gy} GE")
                slug = label.lower().replace(" ", "-").replace("\u262A\uFE0F-", "")
                uid = f"gaian-{gy}-{mn:02d}-{dn:02d}-{slug}@order.life"
                events.append((gd, _vevent(gd, label, desc, uid)))
    except Exception:
        pass

    return events


def _ical_year_daily(gy, month_display, lang="en", ancestor_window=None):
    """Return list of (date, vevent_str) for every day of a Gaian year. With ancestor_window (lo, hi), only days in it
    name the ancestors (Emma, 2026-11-12: "extend it to full current calendar year plus two adjacent ones, but only
    ancestors listed in +/- 6 months from it")."""
    events = []
    is_leap = _is_gaian_leap(gy)
    num_months = 14 if is_leap else 13

    for mn in range(1, num_months + 1):
        days_in_m = 7 if mn == 14 else 28
        m = MONTHS[mn - 1]
        for dn in range(1, days_in_m + 1):
            try:
                gd = _gaian_day_to_greg(gy, mn, dn)
            except Exception:
                continue
            mname = (_MONTH_NAMES_JA.get(m["id"], m["id"].capitalize())
                     if lang == "ja" else m["id"].capitalize())
            day_fmt = f"{dn}日" if lang == "ja" else f"{dn},"
            summary = f"{m['symbol']} {mname} {day_fmt} {gy} GE"
            title = _chapter_title((mn - 1) * 28 + dn) if mn <= 13 else ""
            if title:
                summary += f" · \U0001F4D6 {title}"
            named   = ancestor_window is None or ancestor_window[0] <= gd <= ancestor_window[1]
            desc    = "\n".join([gaian_day_description(gy, mn, dn)] + (_ancestor_lines(mn, dn) if named else []))
            uid     = f"gaian-{gy}-{mn:02d}-{dn:02d}-daily@order.life"
            events.append((gd, _vevent(gd, summary, desc, uid)))

    return events


def _ical_year_ancestors(gy, month_display):
    """Return list of (date, vevent_str): one event per day naming every ancestor born or died on it."""
    events = []
    num_months = 14 if _is_gaian_leap(gy) else 13
    for mn in range(1, num_months + 1):
        for dn in range(1, (7 if mn == 14 else 28) + 1):
            lines = _ancestor_lines(mn, dn)
            if len(lines) == 1:
                continue
            try:
                gd = _gaian_day_to_greg(gy, mn, dn)
            except Exception:
                continue
            count = len(lines) - 1
            summary = f"\U0001F333 {count} ancestor{'s' if count != 1 else ''} · {month_display[mn]} {dn}"
            uid = f"gaian-{gy}-{mn:02d}-{dn:02d}-ancestors@order.life"
            events.append((gd, _vevent(gd, summary, "\n".join(lines), uid)))
    return events


def _ical_year_seasons(gy, lang="en"):
    """Return list of (date, vevent_str) for Yuletide, the Easter season, Lent, Eastertide and Horus month spans."""
    events = []
    iso_year = gy - 10000

    _names = {
        "en": {
            "horus": "Month of Horus",
            "lent": "\U0001F56F\uFE0F Season of Lent",
            "eastertide": "\U0001F305 Eastertide",
            "ramadan": "\u262A\uFE0F Ramadan",
            "yuletide": "\U0001F384 Yuletide",
            "easter_season": "\U0001F95A The season of probabilistic Easter",
            "halloween": "\U0001F383 Halloween week",
            "thanksgiving": "\U0001F33E Niinamesai / Thanksgiving",
        },
        "ja": {
            "horus": "\u30DB\u30EB\u30B9\u6708",
            "lent": "\U0001F56F\uFE0F \u56DB\u65EC\u7BC0",
            "ramadan": "\u262A\uFE0F \u30E9\u30DE\u30C0\u30FC\u30F3",
            "eastertide": "\U0001F305 \u5FA9\u6D3B\u7BC0",
            "yuletide": "\U0001F384 \u30E6\u30FC\u30EB\u306E\u5B63\u7BC0",
            "easter_season": "\U0001F95A \u78BA\u7387\u306E\u5FA9\u6D3B\u796D\u306E\u5B63\u7BC0",
            "halloween": "\U0001F383 \u30CF\u30ED\u30A6\u30A3\u30F3\u9031\u9593",
            "thanksgiving": "\U0001F33E \u65B0\u5617\u796D\u30FB\u611F\u8B1D\u796D",
        },
    }
    n = _names.get(lang, _names["en"])

    # The two Gaian holiday seasons Emma named on 2026-10-17: "Ophiuchus the 1st to Sagittarius the 1st is
    # Yuletide ... its own holiday season ... an important holiday season" (through the Horus days in a leap
    # year, to New Year's Day, Aster Day), and "Aquarius the 8th to Pisces the 28th is the season of
    # probabilistic Easter" (the five possible Easters). She also named a loose Leo 14 to Libra 28 stretch,
    # "not really quite organized into a season", so it is not drawn as one.
    try:
        y_start = _gaian_day_to_greg(gy, 13, 1)
        y_end   = _gaian_day_to_greg(gy + 1, 1, 1)
        yule_desc = (f"Yuletide: Ophiuchus 1, {gy} GE ({_fmt_greg(y_start)}) to Sagittarius 1, {gy + 1} GE "
                     f"({_fmt_greg(y_end)}), New Year's Day. The holiday season of the last month of the "
                     f"year, the month of the twenty-first century, with Christmas in it.")
        events.append((y_start, _vevent_span(
            y_start, y_end + datetime.timedelta(days=1),
            n["yuletide"], yule_desc,
            f"gaian-{gy}-yuletide@order.life"
        )))
        e_start = _gaian_day_to_greg(gy, 3, 8)
        e_end   = _gaian_day_to_greg(gy, 4, 28)
        es_desc = (f"The season of probabilistic Easter: Aquarius 8 ({_fmt_greg(e_start)}) to Pisces 28 "
                   f"({_fmt_greg(e_end)}), {gy} GE, the span of the five possible Easters.")
        events.append((e_start, _vevent_span(
            e_start, e_end + datetime.timedelta(days=1),
            n["easter_season"], es_desc,
            f"gaian-{gy}-easter-season@order.life"
        )))
    except Exception:
        pass

    # Halloween week (Libra 21-28) and the Niinamesai/Thanksgiving period (Scorpio 16-25), as multi-day spans like
    # Lent: the same two spans as the year-festivals page (static/js/year-festivals.js), in the feed her Google
    # Calendar subscribes to (Emma, 2026-11-27: "they are to be in the .ics").
    try:
        h_start = _gaian_day_to_greg(gy, 11, 21)
        h_end   = _gaian_day_to_greg(gy, 11, 28)
        events.append((h_start, _vevent_span(
            h_start, h_end + datetime.timedelta(days=1),
            n["halloween"],
            f"Halloween week: Libra 21 ({_fmt_greg(h_start)}) to Libra 28 ({_fmt_greg(h_end)}), {gy} GE.",
            f"gaian-{gy}-halloween-week@order.life"
        )))
        t_start = _gaian_day_to_greg(gy, 12, 16)
        t_end   = _gaian_day_to_greg(gy, 12, 25)
        events.append((t_start, _vevent_span(
            t_start, t_end + datetime.timedelta(days=1),
            n["thanksgiving"],
            f"Niinamesai and Thanksgiving: Scorpio 16 ({_fmt_greg(t_start)}) to Scorpio 25 ({_fmt_greg(t_end)}), "
            f"{gy} GE.",
            f"gaian-{gy}-niinamesai-thanksgiving@order.life"
        )))
    except Exception:
        pass

    # Horus month (leap years only) — 7 intercalary days between Ophiuchus and Sagittarius
    if _is_gaian_leap(gy):
        try:
            h_start = _gaian_day_to_greg(gy, 14, 1)
            h_end   = _gaian_day_to_greg(gy, 14, 7)
            horus_desc = (f"Month of Horus: {_fmt_greg(h_start)} to {_fmt_greg(h_end)}. "
                          f"Seven intercalary days outside the regular calendar year, "
                          f"occurring only in 53-week years.")
            events.append((h_start, _vevent_span(
                h_start, h_end + datetime.timedelta(days=1),
                n["horus"], horus_desc,
                f"gaian-{gy}-horus-month@order.life"
            )))
        except Exception:
            pass

    try:
        easter    = _easter_gregorian(iso_year)
        ash_wed   = easter - datetime.timedelta(days=46)
        pentecost = easter + datetime.timedelta(days=49)

        lent_desc = (f"Season of Lent: {_fmt_greg(ash_wed)} to {_fmt_greg(easter - datetime.timedelta(days=1))}. "
                     f"40 days of fasting and reflection before Easter.")
        events.append((ash_wed, _vevent_span(
            ash_wed, easter,
            n["lent"], lent_desc,
            f"gaian-{gy}-lent-season@order.life"
        )))

        easter_monday = easter + datetime.timedelta(days=1)
        tide_desc = (f"Eastertide: {_fmt_greg(easter_monday)} to {_fmt_greg(pentecost)}. "
                     f"From Easter Monday to Pentecost.")
        events.append((easter_monday, _vevent_span(
            easter_monday, pentecost + datetime.timedelta(days=1),
            n["eastertide"], tide_desc,
            f"gaian-{gy}-eastertide@order.life"
        )))

        # Ramadan as a span beside its four Fridays (Emma, 2026-10-24: "Ramadan should appear as a span plus the four
        # Fridays, but ... our effective way that we treat Ramadan is through the four Fridays"; "when Ramadan
        # overlaps with Lent, we perceive it as being auspicious").
        ram, fitr, _adha = _islamic_events_for_year(iso_year)
        if ram:
            ram_desc = (f"Ramadan: {_fmt_greg(ram)} to {_fmt_greg(fitr - datetime.timedelta(days=1))}. "
                        f"Kept through its four Fridays.")
            if ram <= easter - datetime.timedelta(days=1) and ash_wed <= fitr - datetime.timedelta(days=1):
                ram_desc += " This year it overlaps Lent, which is auspicious."
            events.append((ram, _vevent_span(
                ram, fitr,
                n["ramadan"], ram_desc,
                f"gaian-{gy}-ramadan@order.life"
            )))
    except Exception:
        pass
    return events


# The daily prayers, timed on Pacific time (the site's own clock, site_today()) and repeated by RRULE so they
# cost a few lines rather than one event a day. Emma, 2026-10-23: "noon prayers for every place", "5pm candle
# lighting", "Jummah whenever on Friday it is appropriate", "Noon and 5pm prayers all time". Jummah is held in
# the noon (Dhuhr) hour; 1pm is the usual congregation time.
_ICAL_TZ_PACIFIC = (
    # Vancouver time (Emma, 2026-11-10: "switch to Vancouver time"). British Columbia kept UTC-7 when the clocks went
    # back on 1 November 2026, while Los Angeles went to UTC-8, so a feed pinned to Los Angeles showed every prayer an
    # hour late in Vancouver. Summer/winter time until then; UTC-7 all year from 1 November 2026.
    "BEGIN:VTIMEZONE\r\nTZID:America/Vancouver\r\n"
    "BEGIN:DAYLIGHT\r\nTZOFFSETFROM:-0800\r\nTZOFFSETTO:-0700\r\nTZNAME:PDT\r\n"
    "DTSTART:19700308T020000\r\nRRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=2SU;UNTIL=20260308T100000Z\r\nEND:DAYLIGHT\r\n"
    "BEGIN:STANDARD\r\nTZOFFSETFROM:-0700\r\nTZOFFSETTO:-0800\r\nTZNAME:PST\r\n"
    "DTSTART:19701101T020000\r\nRRULE:FREQ=YEARLY;BYMONTH=11;BYDAY=1SU;UNTIL=20251102T090000Z\r\nEND:STANDARD\r\n"
    "BEGIN:STANDARD\r\nTZOFFSETFROM:-0700\r\nTZOFFSETTO:-0700\r\nTZNAME:MST\r\n"
    "DTSTART:20261101T020000\r\nEND:STANDARD\r\n"
    "END:VTIMEZONE\r\n"
)

# (uid key, hour, minutes long, BYDAY or None for daily, summary en, summary ja, description en)
# The four daily prayers (Emma, 2026-10-24: "11:45 pm, 5pm, Noon, 8am") and the two Friday ones; hours on Pacific
# time, (hour, minute) where the minute is not 0.
_ICAL_PRAYERS = [
    ("morning", 8, 15, None, "\U0001F557 Morning prayer", "\U0001F557 \u671d\u306e\u7948\u308a",
     "\U0001F557 The morning prayer, every day at 8:00 Vancouver time.\n\U0001F4D6 the day's chapter: https://order.life/gaiad/"),
    ("noon", 12, 15, None, "\U0001F55B Noon prayer", "\U0001F55B \u6b63\u5348\u306e\u7948\u308a",
     "\U0001F55B The noon prayer, every day at 12:00 Vancouver time.\n\U0001F4D6 the readings: https://order.life/gaiad/"),
    # The 2pm prayer (Emma, 2026-11-10: "Need 2pm event every day").
    ("afternoon", 14, 15, None, "\U0001F551 2pm prayer", "\U0001F551 午後2時の祈り",
     "\U0001F551 The afternoon prayer, every day at 14:00 Vancouver time.\n\U0001F4D6 the readings: https://order.life/gaiad/"),
    ("five", 17, 15, None, "\U0001F554 5pm prayer", "\U0001F554 \u5348\u5f8c5\u6642\u306e\u7948\u308a",
     "\U0001F554 The evening prayer, every day at 17:00 Vancouver time.\n\U0001F4C5 calendar: https://order.life/calendar/"),
    ("night", (23, 45), 15, None, "\U0001F319 Night prayer", "\U0001F319 \u591c\u306e\u7948\u308a",
     "\U0001F319 The night prayer, every day at 23:45 Vancouver time, before the day turns.\n\U0001F4C5 calendar: https://order.life/calendar/"),
    ("candles", 17, 15, "FR", "\U0001F56F\uFE0F Sabbath candle lighting",
     "\U0001F56F\uFE0F \u5b89\u606f\u65e5\u306e\u30ad\u30e3\u30f3\u30c9\u30eb\u70b9\u706f",
     "\U0001F56F\uFE0F Light the candles at 5pm Vancouver time: the three Sabbaths, Friday to Sunday, begin.\n"
     "\U0001F4C5 the week: https://order.life/calendar/week/"),
    ("jummah", 13, 60, "FR", "\U0001F54C Jummah", "\U0001F54C \u30b8\u30e5\u30e0\u30a2\uff08\u91d1\u66dc\u793c\u62dd\uff09",
     "\U0001F54C Friday congregational prayer, in the noon hour.\n\U0001F4C5 the week: https://order.life/calendar/week/"),
    # More texture for the second and third Sabbaths (Emma, 2026-11-10: "Three Sabbaths need more texture").
    ("shabbat", 10, 60, "SA", "\U0001F54D Shabbat morning", "\U0001F54D 安息日の朝",
     "\U0001F54D The second Sabbath, Lambda (Λ), Leona's day: rest, growth and discipline. The Shabbat morning gathering.\n"
     "\U0001F4C5 the week: https://order.life/calendar/week/saturday/"),
    ("lordsday", 11, 60, "SU", "⛪ The Lord's Day", "⛪ 主の日",
     "⛪ The third Sabbath, Omega (Ω), Andromeda's day: aspiration and the future. The Lord's Day service.\n"
     "\U0001F4C5 the week: https://order.life/calendar/week/sunday/"),
]


def _ical_prayers(first_day, last_day, lang="en"):
    """The timed prayers as one VEVENT per prayer per day, from first_day to last_day (dates), each titled with its
    Gaian date and chapter (Emma, 2026-10-24: "The entire purpose of them is to include the date"; she chose
    "Gaian date + chapter"). They are intentionally NOT repeating events (Emma: "They are intentionally not repeating
    events ... the purpose of them is to force Apple Watch to display the date"). Never turn them back into an RRULE."""
    out = []
    d = first_day
    while d <= last_day:
        g = gregorian_to_gaian(d)
        mn, dn, gy = g["month"], g["day"], g["year"]
        m = MONTHS[mn - 1]
        mname = _MONTH_NAMES_JA.get(m["id"], m["id"].capitalize()) if lang == "ja" else m["id"].capitalize()
        date_label = f"{m['symbol']} {mname} {dn}日 {gy} GE" if lang == "ja" else f"{m['symbol']} {mname} {dn}, {gy} GE"
        doy = (mn - 1) * 28 + dn
        title = _chapter_title(doy) if mn <= 13 else ""
        day_label = date_label + (f" \u00b7 \U0001F4D6 {title}" if title else "")
        for key, hour, minutes, byday, summ_en, summ_ja, desc in _ICAL_PRAYERS:
            if byday and d.weekday() != {"FR": 4, "SA": 5, "SU": 6}[byday]:
                continue
            h, mi = hour if isinstance(hour, tuple) else (hour, 0)
            begin = datetime.datetime.combine(d, datetime.time(h, mi))
            end = begin + datetime.timedelta(minutes=minutes)
            summary = f"{summ_ja if lang == 'ja' else summ_en} \u00b7 {day_label}"
            body = f"{desc}\n\U0001F4C5 {_fmt_greg(d)}"
            if mn <= 13:
                body += f"\n\U0001F4D6 chapter {doy}: https://order.life/gaiad/{doy:03d}/"
            lines = [
                "BEGIN:VEVENT",
                f"DTSTART;TZID=America/Vancouver:{begin:%Y%m%dT%H%M%S}",
                f"DTEND;TZID=America/Vancouver:{end:%Y%m%dT%H%M%S}",
                f"SUMMARY:{_ical_text(summary)}",
                f"DESCRIPTION:{_ical_desc(body)}",
                _ICAL_DTSTAMP,
                f"UID:prayer-{key}-{d:%Y%m%d}@order.life",
                "END:VEVENT",
            ]
            out.append("".join(_ical_fold(l) for l in lines))
        d += datetime.timedelta(days=1)
    return out


def generate_ical_files(site_dir):
    """Generate Gaian Calendar .ics files into site/calendar/ical/."""
    ical_dir = site_dir / "calendar" / "ical"
    ical_dir.mkdir(parents=True, exist_ok=True)

    today      = site_today()
    current_ge = today.isocalendar()[0] + 10000

    # month_display: num → display name (capitalize id, "scorpio" → "Scorpio")
    month_display = {m["num"]: m["id"].capitalize() for m in MONTHS}

    files = {
        "current.ics": {
            "years":    range(current_ge - 1, current_ge + 2),
            "window":   True,
            "calname":  "Gaian Calendar (Current)",
            "caldesc":  "Gaian perpetual calendar: daily events, holidays, seasons and prayers",
            "daily":    True,
            "seasons":  True,
            "prayers":  True,
            "lang":     "en",
        },
        "current_ja.ics": {
            "years":    range(current_ge - 1, current_ge + 2),
            "window":   True,
            "calname":  "ガイア暦（現在）",
            "caldesc":  "ガイア暦：日々の出来事、祭日、季節と祈り",
            "daily":    True,
            "seasons":  True,
            "prayers":  True,
            "lang":     "ja",
        },
        "gaian-holidays-extended.ics": {
            "years":    range(12000, 12041),
            "calname":  "Gaian Calendar Holidays 12000-12040",
            "caldesc":  "Gaian perpetual calendar holidays and Christian season, 2000-2040",
            "daily":    False,
            "seasons":  False,
            "lang":     "en",
        },
    }

    # The current feeds cover the whole current Gaian year and the years either side of it, and name the ancestors only
    # within six months of the build (Emma, 2026-11-12: "the calendar isn't even a full year. Is way too small in order
    # to get the ancestors to fit. Imo extend it to full current calendar year plus two adjacent ones, but only
    # ancestors listed in +/- 6 months from it"). This replaces her 2026-10-24 "+/- 6 months" window for everything:
    # three whole years with every ancestor named had made 7 MB.
    anc_window = (today - datetime.timedelta(days=183), today + datetime.timedelta(days=183))

    for filename, cfg in files.items():
        lang = cfg.get("lang", "en")
        events = []
        for gy in cfg["years"]:
            if gy - 10000 < 1:
                continue
            if cfg.get("holidays", True):
                events += _ical_year_holidays(gy, month_display, lang)
            if cfg.get("ancestors"):
                events += _ical_year_ancestors(gy, month_display)
            if cfg["daily"]:
                events += _ical_year_daily(gy, month_display, lang,
                                           ancestor_window=anc_window if cfg.get("window") else None)
            if cfg["seasons"]:
                events += _ical_year_seasons(gy, lang)
        events.sort(key=lambda x: x[0])

        header = (
            "BEGIN:VCALENDAR\r\n"
            "VERSION:2.0\r\n"
            "PRODID:-//Order of Life//Gaian Calendar//EN\r\n"
            + _ical_fold(f"X-WR-CALNAME:{_ical_text(cfg['calname'])}")
            + _ical_fold(f"X-WR-CALDESC:{_ical_text(cfg['caldesc'])}") +
            "CALSCALE:GREGORIAN\r\n"
            "METHOD:PUBLISH\r\n"
            # Ask subscribing apps to re-fetch twice a day; the site rebuilds every night (Apple and
            # Outlook honour these; Google Calendar sets its own pace).
            "REFRESH-INTERVAL;VALUE=DURATION:PT12H\r\n"
            "X-PUBLISHED-TTL:PT12H\r\n"
        )
        if cfg.get("prayers"):
            first_gy = next(gy for gy in cfg["years"] if gy - 10000 >= 1)
            # One event per prayer per day across the window, each with its date (_ical_prayers). The nightly
            # rebuild moves the window forward.
            first, last = _gaian_day_to_greg(first_gy, 1, 1), _gaian_day_to_greg(cfg["years"][-1] + 1, 1, 1)
            prayers = _ICAL_TZ_PACIFIC + "".join(_ical_prayers(first, last, lang))
        else:
            prayers = ""
        content = header + prayers + "".join(ev for _, ev in events) + "END:VCALENDAR\r\n"
        (ical_dir / filename).write_bytes(content.encode("utf-8"))
        print(f"  iCal {filename}: {len(events)} events")


# ── RSS Feed Generation ──────────────────────────────────────────────────

def generate_rss_feed(site_dir, chapters):
    """Generate an RSS feed with daily Gaiad chapter readings.

    Each item represents one day of the current Gaian year.  Items up to and
    including today are emitted so that RSS readers surface the latest chapter
    on each new day.
    """
    from xml.sax.saxutils import escape as xml_escape

    today = site_today()
    gaian = gregorian_to_gaian(today)
    gy = gaian["year"]
    today_doy = day_of_year(gaian["month"], gaian["day"])

    items = []
    for ch_num in range(1, 365):
        # Only emit items up to today
        if ch_num > today_doy:
            break

        ch_month = ((ch_num - 1) // 28) + 1
        ch_day = ((ch_num - 1) % 28) + 1
        m = MONTHS[ch_month - 1]
        month_name = m["id"].capitalize()
        symbol = m["symbol"]

        greg = _gaian_day_to_greg(gy, ch_month, ch_day)

        # Holiday info for this day
        holidays = []
        for (mn, dn, summary, _slug) in _ICAL_FIXED:
            if mn == ch_month and dn == ch_day:
                holidays.append(summary)

        # Chapter content
        ch_data = chapters.get(ch_num)
        ch_title = ch_data[0] if ch_data else f"Chapter {ch_num}"
        ch_text = ch_data[1] if ch_data else ""

        # Build the message
        gaian_date = f"{symbol} {month_name} {ch_day}, {gy} GE"
        if holidays:
            holiday_str = " and ".join(holidays)
            title = f"{gaian_date} — {holiday_str} — Chapter {ch_num}: {ch_title}"
            intro = (f"Today is {gaian_date}. It is {holiday_str}, "
                     f"and here is chapter {ch_num}, the daily reading.")
        else:
            title = f"{gaian_date} — Chapter {ch_num}: {ch_title}"
            intro = (f"Today is {gaian_date}, "
                     f"and here is chapter {ch_num}, the daily reading.")

        # RFC-822 date for pubDate
        pub_date = greg.strftime("%a, %d %b %Y 00:00:00 +0000")

        link = f"https://order.life/gaiad/{ch_num:03d}/"
        guid = f"gaiad-{gy}-{ch_num:03d}@order.life"

        # Build description: intro + full chapter text
        description = f"{intro}\n\n{ch_text}"

        items.append(
            f"    <item>\n"
            f"      <title>{xml_escape(title)}</title>\n"
            f"      <link>{link}</link>\n"
            f"      <guid isPermaLink=\"false\">{guid}</guid>\n"
            f"      <pubDate>{pub_date}</pubDate>\n"
            f"      <description>{xml_escape(description)}</description>\n"
            f"    </item>"
        )

    # Most recent first
    items.reverse()

    rss = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        '  <channel>\n'
        '    <title>Gaiad — Daily Reading</title>\n'
        '    <link>https://order.life/gaiad/</link>\n'
        '    <atom:link href="https://order.life/feed.xml" rel="self" type="application/rss+xml"/>\n'
        '    <description>The daily chapter reading from the Gaiad, the scripture of Lifeism.</description>\n'
        '    <language>en</language>\n'
        f'    <lastBuildDate>{site_today().strftime("%a, %d %b %Y 00:00:00 +0000")}</lastBuildDate>\n'
        + "\n".join(items) + "\n"
        '  </channel>\n'
        '</rss>\n'
    )

    feed_path = site_dir / "feed.xml"
    feed_path.write_text(rss, encoding="utf-8")
    print(f"  RSS feed: {len(items)} items → feed.xml")



# ── Festival Data Generator ──────────────────────────────────────────────────

def generate_gedcom(out_path):
    """Write the whole genealogy to out_path as GEDCOM 5.5.1 and return its stats.

    The exporter lives in wiki-scripts/ with the rest of the genealogy toolchain and is
    stdlib-only, so it runs in CI unchanged. A failure here must not take the site down —
    the page falls back to zeroed stats and simply reports no file.
    """
    try:
        sys.path.insert(0, str(SCRIPT_DIR / "wiki-scripts"))
        from export_gedcom import build_gedcom

        stats = build_gedcom(out_path)
        print(f"  {stats['individuals']:,} individuals, {stats['families']:,} families, "
              f"{stats['bytes'] / 1048576:.1f} MB")
        return stats
    except Exception as e:
        print(f"  ERROR exporting GEDCOM: {e}")
        return {"individuals": 0, "families": 0, "deep_time_dates": 0, "bytes": 0}


def load_portraits():
    """{slug or id: file} from static/portraits/index.tsv (scripts/make_portraits.py)."""
    out = {}
    index = SCRIPT_DIR / "static" / "portraits" / "index.tsv"
    if index.exists():
        for row in index.read_text(encoding="utf-8").splitlines()[1:]:
            file, _, match = row.split("\t")
            for m in match.split(","):
                out[m] = file
    return out


def generate_gedcom7(out_path):
    """Write the genealogy as GEDCOM 7 (wiki-scripts/export_gedcom7.py) to out_path.

    Like generate_gedcom, a failure here must not take the site down.
    """
    try:
        sys.path.insert(0, str(SCRIPT_DIR / "wiki-scripts"))
        # The one /gaiad.ged (Emma, 2026-10-15): the Gaiad's individuals by first appearance, then her ancestry.
        from build_gaiad_ged import build as build_gaiad_ged, next_free

        stats = build_gaiad_ged(next_free(out_path))
        print(f"  {stats['text individuals']:,} text individuals, {stats['ancestry individuals']:,} ancestry individuals, "
              f"{stats['bytes'] / 1048576:.1f} MB")
        return stats
    except Exception as e:
        print(f"  ERROR exporting GEDCOM 7: {e}")
        return None


def generate_festival_data_js(static_dst):
    """Generate static/js/festival-data.js with Hebrew and Islamic calendar data.

    Hebrew dates (Passover, Hanukkah) via pyluach — covers 1 CE to 2150 CE
    (pyluach cannot represent BCE Gregorian dates).
    Islamic dates (Ramadan, Eid al-Fitr, Eid al-Adha) via hijridate (Umm
    al-Qura) where supported, tabular fallback otherwise; covers 1930–2150 CE.
    """
    import math
    from pyluach import dates as heb_dates

    HEBREW_YEAR_START = 1
    ISLAMIC_YEAR_START = 1930
    YEAR_END = 2150

    # ── Hebrew calendar ───────────────────────────────────────────────────────
    # Jewish days begin at nightfall, so "Passover" in the sense of the seder
    # night falls on the *evening* of the day before 15 Nisan in the Gregorian
    # calendar.  We subtract 1 day from pyluach's Gregorian date to match the
    # conventional display (the candle-lighting / celebration evening).

    def passover_evening(g_year):
        """Return (month_0indexed, day) for the Passover seder evening, or None."""
        try:
            h = heb_dates.HebrewDate(g_year + 3760, 1, 15)  # 15 Nisan
            g = h.to_greg()
            d = datetime.date(g.year, g.month, g.day) - datetime.timedelta(days=1)
            return d.month - 1, d.day
        except Exception:
            return None

    def hanukkah_evening(g_year):
        """Return (month_0indexed, day) for the first Hanukkah candle, or None."""
        try:
            h = heb_dates.HebrewDate(g_year + 3761, 9, 25)  # 25 Kislev
            g = h.to_greg()
            d = datetime.date(g.year, g.month, g.day) - datetime.timedelta(days=1)
            return d.month - 1, d.day
        except Exception:
            return None

    # ── Islamic calendar — uses module-level _islamic_events_for_year ────────

    # ── Build JS table strings ────────────────────────────────────────────────

    def fmt_md(d):
        """Format a date as JS [year, month0, day] array literal."""
        return f"[{d.year},{d.month - 1},{d.day}]"

    passover_rows, hanukkah_rows, islamic_rows = [], [], []

    for g_year in range(HEBREW_YEAR_START, YEAR_END + 1):
        p = passover_evening(g_year)
        if p:
            passover_rows.append(f"  {g_year}:[{p[0]},{p[1]}]")

        h = hanukkah_evening(g_year)
        if h:
            hanukkah_rows.append(f"  {g_year}:[{h[0]},{h[1]}]")

    for g_year in range(ISLAMIC_YEAR_START, YEAR_END + 1):
        ram, fitr, adha = _islamic_events_for_year(g_year)
        if ram:
            islamic_rows.append(
                f"  {g_year}:{{ram:{fmt_md(ram)},fitr:{fmt_md(fitr)},adha:{fmt_md(adha)}}}"
            )

    js_lines = [
        "// festival-data.js — generated by build.py. Do not edit manually.",
        f"// Hebrew: pyluach, {HEBREW_YEAR_START} CE – {YEAR_END} CE.",
        f"// Islamic: hijridate (Umm al-Qura, 1924–2077 CE) with tabular fallback;",
        f"// covers {ISLAMIC_YEAR_START}–{YEAR_END} CE. Dates are approximate (±1–2 days).",
        "// Hebrew sunset convention: date shown is when the holiday begins",
        "// at nightfall (one day before the Hebrew calendar date).",
        "",
        "// Passover seder evening (15 Nisan). Format: [month_0indexed, day].",
        "const PASSOVER_GY = {",
        ",\n".join(passover_rows),
        "};",
        "",
        "// Hanukkah first candle (25 Kislev). Format: [month_0indexed, day].",
        "const HANUKKAH_GY = {",
        ",\n".join(hanukkah_rows),
        "};",
        "",
        "// Islamic events keyed by Gregorian year of 1 Ramadan.",
        "// Each field stores [absolute_year, month_0indexed, day] so dates that",
        "// spill into the next Gregorian year are represented correctly.",
        "const ISLAMIC_GY = {",
        ",\n".join(islamic_rows),
        "};",
        "",
        "// Fixed Gaian holidays. extensions (if any) link to real-world holidays.",
        "// month/day are Gaian (perpetual).",
        "const GAIAN_FIXED_EXTENSIONS = " + json.dumps([
            {
                "month": h["month"],
                "day": h["day"],
                "emoji": h.get("emoji", ""),
                "summary": h["summary"],
                "extensions": h.get("extensions", []),
            }
            for h in _GAIAN_DAYS["holidays"]
            if h.get("summary")
        ], ensure_ascii=False) + ";",
        "",
    ]
    js = "\n".join(js_lines)

    js_path = static_dst / "js" / "festival-data.js"
    js_path.parent.mkdir(parents=True, exist_ok=True)
    with open(js_path, "w", encoding="utf-8") as f:
        f.write(js)

    print(f"  {len(passover_rows)} Passovers ({HEBREW_YEAR_START}–{YEAR_END}),"
          f" {len(hanukkah_rows)} Hanukkah, {len(islamic_rows)} Islamic years"
          f" ({ISLAMIC_YEAR_START}–{YEAR_END})")


# ── Build Functions ────────────────────────────────────────────────────────

def build_site():
    """Main build function."""
    translations = load_translations()
    glossary = load_glossary()
    chapters = load_chapters()
    further_reading = load_further_reading()
    weekday_names = load_weekday_names()
    wiki_pages = load_wiki_pages()
    genealogy = load_genealogy()
    fudoki_divisions = load_fudoki_data()
    # The site's day is Pacific time, not the build runner's UTC: with UTC the homepage showed tomorrow
    # after a Pacific-evening push. The build's day is only the no-JS fallback (see site_today).
    today = site_today()
    gaian_today = gregorian_to_gaian(today)
    iso_weekday = today.isoweekday()  # Mon=1..Sun=7
    gaian_today_doy = day_of_year(gaian_today["month"], gaian_today["day"])
    daily_reading_chapter = gaian_today_doy if gaian_today_doy <= 364 else None

    # Pre-resolve daily chapter content for homepage embedding
    daily_chapter_data = chapters.get(daily_reading_chapter) if daily_reading_chapter else None
    daily_chapter_title = daily_chapter_data[0] if daily_chapter_data else None
    daily_chapter_text = daily_chapter_data[1] if daily_chapter_data else None
    if daily_reading_chapter:
        _dc_month_idx = ((daily_reading_chapter - 1) // 28) + 1
        daily_chapter_day_num = ((daily_reading_chapter - 1) % 28) + 1
        daily_chapter_month = MONTHS[_dc_month_idx - 1] if _dc_month_idx <= 14 else None
    else:
        daily_chapter_month = None
        daily_chapter_day_num = None
    daily_chapter_further_reading = (
        further_reading.get(daily_reading_chapter, []) if daily_reading_chapter else []
    )

    print(f"Loaded {len(chapters)} Gaiad chapters, {len(wiki_pages)} wiki pages")

    # Pre-extract wiki content for day pages
    day_wiki_content = {}  # key: (month_id, day_num) -> {"intro": ..., "overview": ...}
    month_wiki_content = {}  # key: month_id -> {"intro": ..., "overview": ...}

    for title, wikitext in wiki_pages.items():
        # Day pages: "Sagittarius 1", "Capricorn 15", etc.
        day_match = re.match(r'^(\w+)\s+(\d+)$', title)
        if day_match:
            wiki_month = day_match.group(1)
            wiki_day = int(day_match.group(2))
            month_id = WIKI_MONTH_TO_ID.get(wiki_month)
            if month_id:
                day_wiki_content[(month_id, wiki_day)] = {
                    "intro": extract_wiki_intro(wikitext),
                    "overview": extract_wiki_overview(wikitext),
                }
            continue
        # Month pages: "Sagittarius", "Capricorn", etc.
        if title in WIKI_MONTH_TO_ID:
            month_id = WIKI_MONTH_TO_ID[title]
            month_wiki_content[month_id] = {
                "intro": extract_wiki_intro(wikitext),
                "overview": extract_wiki_overview(wikitext),
            }

    # Set up Jinja2
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html"]),
    )

    # Custom Jinja2 filters for Hallowings pages
    def format_number(value):
        """Format integer with comma separators, or em-dash for None."""
        if value is None:
            return "\u2014"
        return f"{int(value):,}"

    def format_area(value):
        """Format area with comma separators + km², or em-dash for None."""
        if value is None:
            return "\u2014"
        return f"{value:,.0f} km\u00b2"

    def wikimedia_thumb(filename, width=300):
        """Return Wikimedia Commons thumbnail URL for a filename."""
        if not filename:
            return ""
        encoded = urllib.parse.quote(filename.replace(" ", "_"), safe="/:+")
        return f"https://commons.wikimedia.org/wiki/Special:FilePath/{encoded}?width={width}"

    if md is None:
        print(
            "WARNING: markdown package not found; using plain paragraph fallback for simple_md. "
            "Install with: pip install markdown"
        )

    def simple_md(text):
        """Convert markdown text to HTML, with a safe plain-text fallback."""
        if not text:
            return ""
        if md is not None:
            return Markup(md.markdown(text, extensions=["tables"]))

        def fmt_inline(s):
            s = escape(s)
            s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2">\1</a>', s)
            s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
            s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
            return s

        html = []
        in_list = False
        paragraph = []

        def flush_paragraph():
            nonlocal paragraph
            if paragraph:
                html.append(f"<p>{' '.join(paragraph)}</p>")
                paragraph = []

        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                flush_paragraph()
                if in_list:
                    html.append("</ul>")
                    in_list = False
                continue

            heading = re.match(r"^(#{1,6})\s+(.*)$", line)
            if heading:
                flush_paragraph()
                if in_list:
                    html.append("</ul>")
                    in_list = False
                level = len(heading.group(1))
                html.append(f"<h{level}>{fmt_inline(heading.group(2))}</h{level}>")
                continue

            bullet = re.match(r"^[-*]\s+(.*)$", line)
            if bullet:
                flush_paragraph()
                if not in_list:
                    html.append("<ul>")
                    in_list = True
                html.append(f"<li>{fmt_inline(bullet.group(1))}</li>")
                continue

            paragraph.append(fmt_inline(line))

        flush_paragraph()
        if in_list:
            html.append("</ul>")

        return Markup("".join(html))

    env.filters["simple_md"] = simple_md
    env.filters["format_number"] = format_number
    env.filters["format_area"] = format_area
    env.filters["wikimedia_thumb"] = wikimedia_thumb
    env.filters["nl2br"] = lambda s: Markup(str(s).replace("\n", "<br>\n"))

    # Clean output (build into a temp dir, then swap in)
    if SITE_TMP_DIR.exists():
        shutil.rmtree(SITE_TMP_DIR, ignore_errors=True)
    SITE_TMP_DIR.mkdir(parents=True, exist_ok=True)

    # Copy static assets
    static_src = SCRIPT_DIR / "static"
    static_dst = SITE_TMP_DIR / "static"
    if static_src.exists():
        shutil.copytree(static_src, static_dst)
    else:
        static_dst.mkdir(parents=True, exist_ok=True)

    # Generate computed festival data (Hebrew + Islamic) into static/js/
    print("Generating festival-data.js...")
    generate_festival_data_js(static_dst)

    # Export the genealogy as GEDCOM, served at /gedcom/gaiad.ged
    print("Exporting GEDCOM...")
    gedcom_stats = generate_gedcom(SITE_TMP_DIR / "gedcom" / "gaiad.ged")

    # The same genealogy as GEDCOM 7 with permanent IDs on every person, served at /gaiad.ged
    print("Exporting GEDCOM 7...")
    gedcom7_stats = generate_gedcom7(SITE_TMP_DIR / "gaiad.ged")
    # The preview on /gaiad/ (Emma, 2026-11-10: the PDF and the GEDCOM "with preview text explaining what they are"):
    # the counts, and the opening of the file's first person record (I1, Aster) as it really reads.
    gedcom_preview = None
    try:
        ged_lines = (SITE_TMP_DIR / "gaiad.ged").read_text(encoding="utf-8-sig").splitlines()
        start = ged_lines.index("0 @I1@ INDI")
        gedcom_preview = {
            "people": (gedcom7_stats or {}).get("text individuals", 0) + (gedcom7_stats or {}).get("ancestry individuals", 0),
            "text_people": (gedcom7_stats or {}).get("text individuals", 0),
            "families": (gedcom7_stats or {}).get("families", 0),
            "excerpt": "\n".join(ged_lines[start:start + 14]),
        }
    except Exception as e:
        print(f"  no GEDCOM preview: {e}")

    # Generate iCal files (language-agnostic, root-level). Moved up from the end of the build so the /gaiad/ page can
    # preview them. /gaiad.ical is the daily feed, a copy of /calendar/ical/current.ics, the one Emma subscribes to
    # (Emma, 2026-11-10: "gaiad.ical should exist ... ical is the standard calendar should mirror the one I use").
    print("\nGenerating iCal files...")
    generate_ical_files(SITE_TMP_DIR)
    shutil.copyfile(SITE_TMP_DIR / "calendar" / "ical" / "current.ics", SITE_TMP_DIR / "gaiad.ical")
    # /gaiad.ics is the same feed under the standard extension, the one to subscribe to; .ical is the download
    # (Emma, 2026-11-10: "Current.ics i guess would be gaiad.ics"). current.ics stays: her Google Calendar uses it.
    shutil.copyfile(SITE_TMP_DIR / "calendar" / "ical" / "current.ics", SITE_TMP_DIR / "gaiad.ics")
    ical_preview = None
    try:
        raw = (SITE_TMP_DIR / "gaiad.ical").read_text(encoding="utf-8").replace("\r\n ", "").replace("\n ", "")
        day = site_today().strftime("%Y%m%d")
        unescape = lambda s: s.replace("\\,", ",").replace("\\;", ";")
        timed, title, description = [], "", []
        for block in raw.split("BEGIN:VEVENT")[1:]:
            fields = dict(l.split(":", 1) for l in block.splitlines() if ":" in l)
            start = next((v for k, v in fields.items() if k.startswith("DTSTART")), "")
            if not start.startswith(day):
                continue
            what = unescape(fields.get("SUMMARY", "")).replace("\\n", " ")
            if "T" in start:
                timed.append((f"{start[9:11]}:{start[11:13]}", what))
            elif not title:
                # The day's all-day event as a calendar app shows it (Emma's screenshot, 2026-11-10): its title, then
                # its description: the date, the chapter's summary, the links, the first ancestors.
                title = what
                description = [l for l in unescape(fields.get("DESCRIPTION", "")).split("\\n") if l.strip()]
        t = site_today()
        ical_preview = {"date": f"{t.day} {t.strftime('%B %Y')}", "title": title,
                        "description": description[:10], "events": sorted(timed)[:8]}
    except Exception as e:
        print(f"  no iCal preview: {e}")

    # The EPUB preview: the book's opening, chapter 1's first stanza, as a reader would open it.
    epub_preview = None
    try:
        lines = [l for l in (EPIC_DIR / "chapter_001.md").read_text(encoding="utf-8").splitlines()]
        title = lines[0].lstrip("# ").strip()
        body = [l for l in lines[1:] if l.strip()][:4]
        strip = lambda s: re.sub(r"\{\{[a-z]\|[^|}]*\|([^}]*)\}\}", r"\1", s)
        epub_preview = {"title": strip(title), "lines": [strip(l) for l in body]}
    except Exception as e:
        print(f"  no EPUB preview: {e}")
    # Person records at /wikibase/entity/Q<n>, shown by 404.html from small JSON buckets
    try:
        from entity_index import build as build_entity_index
        n_people, n_buckets = build_entity_index(SITE_TMP_DIR / "wikibase" / "entity" / "_index")
        print(f"  entity index: {n_people:,} people in {n_buckets} buckets")
    except Exception as e:
        print(f"  ERROR writing the entity index: {e}")

    # Write shrine data as static JSON for the map
    print("Writing shrines.json...")
    shrine_data = load_shrine_data()
    print(f"  {len(shrine_data)} shrines with coordinates")
    with open(static_dst / "shrines.json", "w", encoding="utf-8") as f:
        json.dump(shrine_data, f, ensure_ascii=False, separators=(",", ":"))

    # Write compact realm index for the "Your Sacred Land" location widget
    if fudoki_divisions:
        print("Writing realms-index.json...")
        realms_index = [
            {
                "qid": r["qid"],
                "realm_name": r.get("realm_name", r.get("name", "")),
                "country": r.get("country", ""),
                "geoshape": r.get("geoshape", ""),
                "slug": r.get("slug") or r["qid"],
                "good_fudoki": bool(r.get("good_fudoki")),
                "names": r.get("names", {}),
                "realm_names": r.get("realm_names", {}),
            }
            for r in fudoki_divisions
            if r.get("geoshape")
        ]
        with open(static_dst / "realms-index.json", "w", encoding="utf-8") as f:
            json.dump(realms_index, f, ensure_ascii=False, separators=(",", ":"))
        print(f"  {len(realms_index)} realms with geoshapes indexed")

    # Pre-compute base paths for language switcher
    lang_bases = {l: lang_base(l) for l in translations}

    # Build for each language
    for lang, t in translations.items():
        print(f"Building {lang}...")
        # English pages live at root; other languages get a subdirectory
        if lang == DEFAULT_LANG:
            lang_dir = SITE_TMP_DIR
        else:
            lang_dir = SITE_TMP_DIR / lang
        lang_dir.mkdir(parents=True, exist_ok=True)

        # Preferred weekday display names (ritual/restored forms) per language.
        preferred_weekday_names = []
        for wd in WEEKDAYS:
            entry = (weekday_names.get(wd["id"], {}) or {}).get(lang, {})
            name = entry.get("preferred") or entry.get("common")
            # fallback to translation file if weekday-names is incomplete
            if not name:
                try:
                    name = t.get("weekdays", [])[wd["num"] - 1]
                except Exception:
                    name = wd["id"].title()
            preferred_weekday_names.append(name)

        gaian_today_html = build_gaian_date_html(lang, t, gaian_today, iso_weekday, preferred_weekday_names)

        base = lang_base(lang)
        ctx = {
            "lang": lang,
            "base": base,
            "lang_bases": lang_bases,
            "t": t,
            "g": glossary.get(lang, {}),
            "months": MONTHS,
            "elements": ELEMENT_THEMES,
            "weekdays_data": WEEKDAYS,
            "preferred_weekday_names": preferred_weekday_names,
            "gaian_today": gaian_today,
            "gaian_today_html": gaian_today_html,
            "iso_weekday": iso_weekday,
            "daily_reading_chapter": daily_reading_chapter,
            "daily_chapter_title": daily_chapter_title,
            "daily_chapter_text": daily_chapter_text,
            "daily_chapter_month": daily_chapter_month,
            "daily_chapter_day_num": daily_chapter_day_num,
            "daily_chapter_further_reading": (
                daily_chapter_further_reading if lang == DEFAULT_LANG else []
            ),
            "today_gregorian": format_gregorian(today, lang),
            "rtl": lang in ("ar", "he"),
            "languages": list(translations.keys()),
            "is_cjk": lang in ("ja", "zh"),
        }

        # ── Homepage ──
        render_page(env, "index.html", lang_dir / "index.html", ctx)

        month_by_num = {m["num"]: m for m in MONTHS}
        holidays_for_page = []
        for h in _GAIAN_DAYS["holidays"]:
            if not h.get("summary"):
                continue
            mnum = int(h["month"])
            dnum = int(h["day"])
            mobj = month_by_num.get(mnum)
            if not mobj:
                continue
            holidays_for_page.append({
                "month_num": mnum,
                "day_num": dnum,
                "day_of_year": int(h.get("day_of_year") or ((mnum - 1) * 28 + dnum)),
                "month_id": mobj["id"],
                "month_symbol": mobj["symbol"],
                "month_name": t["months"].get(mobj["id"], mobj["id"].title()),
                "weekday_name": preferred_weekday_names[(dnum - 1) % 7],
                "summary": h["summary"],
                "emoji": h.get("emoji", "\U0001F4C5"),
                "slug": h.get("slug"),
                "href": f"{base}/calendar/{mnum:02d}/{dnum:02d}/",
                "extensions": h.get("extensions", []),
            })
        holidays_for_page.sort(key=lambda x: (x["month_num"], x["day_num"], x["summary"]))

        holidays_dir = lang_dir / "holidays"
        holidays_dir.mkdir(parents=True, exist_ok=True)
        render_page(env, "holidays.html", holidays_dir / "index.html", {
            **ctx,
            "holidays": holidays_for_page,
        })

        # ── Calendar section ──
        cal_dir = lang_dir / "calendar"
        cal_dir.mkdir(parents=True, exist_ok=True)
        render_page(env, "calendar/index.html", cal_dir / "index.html", ctx)

        # Datepicker as directory with index.html
        dp_dir = cal_dir / "datepicker"
        dp_dir.mkdir(parents=True, exist_ok=True)
        render_page(env, "calendar/datepicker.html", dp_dir / "index.html", ctx)

        # Gaian Era as directory with index.html
        ge_dir = cal_dir / "gaian-era"
        ge_dir.mkdir(parents=True, exist_ok=True)
        render_page(env, "calendar/gaian-era.html", ge_dir / "index.html", ctx)

        # iCal subscribe landing page — directory with index.html.
        # The .ics files themselves are language-agnostic and written once at
        # /calendar/ical/ by generate_ical_files(); this page links to those
        # absolute URLs, so it is generated per-language for discoverability.
        ical_page_dir = cal_dir / "ical"
        ical_page_dir.mkdir(parents=True, exist_ok=True)
        render_page(env, "calendar/ical.html", ical_page_dir / "index.html", ctx)

        # Year pages — canonical URL: /calendar/{gaian_year}/
        # Pre-generate current Gaian year ±10; all other years are served
        # dynamically via the 404.html client-side router.
        _today      = site_today()
        _iso_year   = _today.isocalendar()[0]  # ISO week-year
        _cur_gaian  = _iso_year + 10000
        YEAR_RANGE  = range(_cur_gaian - 10, _cur_gaian + 11)
        year_dir_root = cal_dir / "year"
        year_dir_root.mkdir(parents=True, exist_ok=True)

        def _yr_redirect(target: str) -> str:
            return (f'<!DOCTYPE html><html><head><meta charset="UTF-8">'
                    f'<meta http-equiv="refresh" content="0; url={target}">'
                    f'<script>window.location.replace({target!r});</script>'
                    f'</head><body></body></html>')

        for gaian_year in YEAR_RANGE:
            # ── Canonical: /calendar/{year}/ ──
            cdir = cal_dir / str(gaian_year)
            cdir.mkdir(parents=True, exist_ok=True)
            render_page(env, "calendar/year.html", cdir / "index.html",
                        {**ctx, "display_year": gaian_year})

            # ── Canonical: /calendar/{year}/festivals/ ──
            fdir = cdir / "festivals"
            fdir.mkdir(parents=True, exist_ok=True)
            render_page(env, "calendar/year-festivals.html", fdir / "index.html",
                        {**ctx, "display_year": gaian_year})

            # ── Redirect: /calendar/year/{year}/ → /calendar/{year}/ ──
            ydir = year_dir_root / str(gaian_year)
            ydir.mkdir(parents=True, exist_ok=True)
            (ydir / "index.html").write_text(
                _yr_redirect(f"{base}/calendar/{gaian_year}/"), encoding="utf-8")

            # ── Redirect: /calendar/year/{year}/festivals/ → /calendar/{year}/festivals/ ──
            yrfdir = ydir / "festivals"
            yrfdir.mkdir(parents=True, exist_ok=True)
            (yrfdir / "index.html").write_text(
                _yr_redirect(f"{base}/calendar/{gaian_year}/festivals/"), encoding="utf-8")

            # ── Floating holidays for this year (Christian + Islamic) ──
            _floating = _floating_holidays_for_year(gaian_year)

            # ── ISO/Horus detection ──
            iso_year = gaian_year - 10000
            _dec28 = datetime.date(iso_year, 12, 28)
            _dow   = _dec28.isoweekday()
            _thu   = _dec28 + datetime.timedelta(days=4 - _dow)
            _jan1  = datetime.date(_thu.year, 1, 1)
            _wks   = ((_thu - _jan1).days + 7) // 7
            has_horus_ym = (_wks == 53)

            for m in MONTHS:
                if m["num"] == 14 and not has_horus_ym:
                    continue
                days_in_m = 7 if m["num"] == 14 else 28

                # ── Canonical: /calendar/{year}/{MM}/ ──
                mdir = cdir / f"{m['num']:02d}"
                mdir.mkdir(parents=True, exist_ok=True)
                render_page(env, "calendar/year-month.html", mdir / "index.html",
                            {**ctx, "display_year": gaian_year,
                             "month_num": m["num"], "month_info": m,
                             "days_in_month_ym": days_in_m})

                # ── Redirect: /calendar/year/{year}/{MM}/ → /calendar/{year}/{MM}/ ──
                yr_mdir = ydir / f"{m['num']:02d}"
                yr_mdir.mkdir(parents=True, exist_ok=True)
                (yr_mdir / "index.html").write_text(
                    _yr_redirect(f"{base}/calendar/{gaian_year}/{m['num']:02d}/"),
                    encoding="utf-8")

                # ── Canonical: /calendar/{year}/{MM}/{DD}/ ──
                for d in range(1, days_in_m + 1):
                    ddir = mdir / f"{d:02d}"
                    ddir.mkdir(parents=True, exist_ok=True)
                    render_page(env, "calendar/year-day.html", ddir / "index.html",
                                {**ctx, "display_year": gaian_year,
                                 "month_num": m["num"], "day_num": d,
                                 "month_info": m,
                                 "floating_holidays": _floating.get((m["num"], d), [])})

                    # ── Redirect: /calendar/year/{year}/{MM}/{DD}/ ──
                    yr_ddir = yr_mdir / f"{d:02d}"
                    yr_ddir.mkdir(parents=True, exist_ok=True)
                    (yr_ddir / "index.html").write_text(
                        _yr_redirect(f"{base}/calendar/{gaian_year}/{m['num']:02d}/{d:02d}/"),
                        encoding="utf-8")

                # ── Canonical: /calendar/{year}/festivals/{MM}/ ──
                mfdir = fdir / f"{m['num']:02d}"
                mfdir.mkdir(parents=True, exist_ok=True)
                render_page(env, "calendar/year-festivals-month.html",
                            mfdir / "index.html",
                            {**ctx, "display_year": gaian_year,
                             "month_num": m["num"], "month_info": m})

                # ── Redirect: /calendar/year/{year}/festivals/{MM}/ ──
                yr_mfdir = yrfdir / f"{m['num']:02d}"
                yr_mfdir.mkdir(parents=True, exist_ok=True)
                (yr_mfdir / "index.html").write_text(
                    _yr_redirect(f"{base}/calendar/{gaian_year}/festivals/{m['num']:02d}/"),
                    encoding="utf-8")

        # ── Weekday pages ──
        def week_redirect(target: str) -> str:
            return (f'<!DOCTYPE html><html><head><meta charset="UTF-8">'
                    f'<meta http-equiv="refresh" content="0; url={target}">'
                    f'<script>window.location.replace({target!r});</script>'
                    f'</head><body></body></html>')
        week_dir = cal_dir / "week"
        week_dir.mkdir(parents=True, exist_ok=True)
        render_page(env, "calendar/week-index.html", week_dir / "index.html", {**ctx})
        for wd in WEEKDAYS:
            # Canonical: /calendar/week/<num>/
            num_dir = week_dir / str(wd["num"])
            num_dir.mkdir(parents=True, exist_ok=True)
            render_page(env, "calendar/weekday.html", num_dir / "index.html", {**ctx, "weekday": wd})
            # Slug alias: /calendar/week/<id>/ → /calendar/week/<num>/
            wd_dir = week_dir / wd["id"]
            wd_dir.mkdir(parents=True, exist_ok=True)
            (wd_dir / "index.html").write_text(week_redirect(f"{base}/calendar/week/{wd['num']}/"), encoding="utf-8")

        # Shorthand /week/* redirects → /calendar/week/<num>/
        week_short_dir = lang_dir / "week"
        week_short_dir.mkdir(parents=True, exist_ok=True)
        (week_short_dir / "index.html").write_text(week_redirect(f"{base}/calendar/week/"), encoding="utf-8")
        for wd in WEEKDAYS:
            # /week/<num>/ → /calendar/week/<num>/
            num_dir = week_short_dir / str(wd["num"])
            num_dir.mkdir(parents=True, exist_ok=True)
            (num_dir / "index.html").write_text(week_redirect(f"{base}/calendar/week/{wd['num']}/"), encoding="utf-8")
            # /week/<id>/ → /calendar/week/<num>/
            wd_short_dir = week_short_dir / wd["id"]
            wd_short_dir.mkdir(parents=True, exist_ok=True)
            (wd_short_dir / "index.html").write_text(week_redirect(f"{base}/calendar/week/{wd['num']}/"), encoding="utf-8")

        # Helper for simple meta-refresh redirects
        def cal_redirect(target: str) -> str:
            return (
                f'<!DOCTYPE html><html><head><meta charset="UTF-8">'
                f'<meta http-equiv="refresh" content="0; url={target}">'
                f'<script>window.location.replace({target!r});</script>'
                f'</head><body></body></html>'
            )

        # ── Month pages ──
        # Canonical URL: /calendar/{MM}/   e.g. /calendar/02/
        # Redirect from: /calendar/{name}/ e.g. /calendar/capricorn/
        for m in MONTHS:
            month_num_str = f"{m['num']:02d}"
            month_dir = cal_dir / month_num_str   # canonical numeric directory
            month_dir.mkdir(parents=True, exist_ok=True)
            days_in_month = 7 if m["num"] == 14 else 28
            wiki_month = month_wiki_content.get(m["id"], {})
            theme = MONTH_THEMES.get(m["id"])
            month_ctx = {
                **ctx,
                "month": m,
                "month_display_name": t["months"].get(m["id"], m["id"].title()),
                "days_in_month": days_in_month,
                "element": ELEMENT_THEMES[m["element"]],
                "wiki_intro": wiki_month.get("intro"),
                "wiki_overview": wiki_month.get("overview"),
                "month_theme_title": theme[0] if theme else None,
                "month_theme_desc": theme[1] if theme else None,
                # the sign and the book (Emma, 2026-11-10)
                "month_sign": _MONTH_SIGNS.get(m["id"]),
                "month_holidays": {
                    h["day"]: {
                        "summary": h["summary"],
                        "emoji": h.get("emoji", ""),
                        "extensions": h.get("extensions", []),
                    }
                    for h in _GAIAN_DAYS["holidays"]
                    if h["month"] == m["num"] and h.get("summary")
                },
            }
            render_page(env, "calendar/month.html", month_dir / "index.html", month_ctx)

            # Name-based redirects: /calendar/{name}/ → /calendar/{MM}/, for the id and any old ids (scorpius)
            name_month_dirs = [cal_dir / n for n in [m["id"], *m.get("aliases", [])]]
            for name_month_dir in name_month_dirs:
                name_month_dir.mkdir(parents=True, exist_ok=True)
                (name_month_dir / "index.html").write_text(
                    cal_redirect(f"{base}/calendar/{month_num_str}/"), encoding="utf-8")

            # Day pages
            for d in range(1, days_in_month + 1):
                day_dir = month_dir / f"{d:02d}"
                day_dir.mkdir(parents=True, exist_ok=True)
                doy = day_of_year(m["num"], d)
                wiki_day = day_wiki_content.get((m["id"], d), {})
                day_ctx = {
                    **month_ctx,
                    "day_num": d,
                    "day_of_year": doy,
                    "chapter_num": doy if doy <= 364 else None,
                    "has_chapter": doy in chapters if doy <= 364 else False,
                    "chapter_summary": _CHAPTER_SUMMARIES.get(doy) if doy <= 364 else None,
                    "day_note": _CUSTOM_DAY_NOTES.get((m["num"], d), ""),
                    "day_holiday": _GAIAN_HOLIDAY_INFO.get((m["num"], d)),
                    "day_extensions": _GAIAN_EXTENSIONS.get((m["num"], d), []),
                    "weekday_num": ((d - 1) % 7) + 1,
                    "weekday_data": WEEKDAYS[((d - 1) % 7)],
                    "wiki_day_intro": wiki_day.get("intro"),
                    "wiki_day_overview": wiki_day.get("overview"),
                    "prev_day": _neighbor_day(m["num"], d, -1, t),
                    "next_day": _neighbor_day(m["num"], d, +1, t),
                }
                render_page(env, "calendar/day.html", day_dir / "index.html", day_ctx)

                # Name-based day redirect: /calendar/{name}/{dd}/ → /calendar/{MM}/{dd}/
                for name_month_dir in name_month_dirs:
                    name_day_dir = name_month_dir / f"{d:02d}"
                    name_day_dir.mkdir(parents=True, exist_ok=True)
                    (name_day_dir / "index.html").write_text(
                        cal_redirect(f"{base}/calendar/{month_num_str}/{d:02d}/"), encoding="utf-8")

        # ── Gaiad Scripture ──
        gaiad_dir = lang_dir / "gaiad"
        gaiad_dir.mkdir(parents=True, exist_ok=True)
        render_page(env, "gaiad/index.html", gaiad_dir / "index.html",
                    {**ctx, "chapters": chapters, "gedcom_preview": gedcom_preview,
                     "ical_preview": ical_preview, "epub_preview": epub_preview})
        # /gaiad/pdf/: the shareable link for the PDF, with a link preview (Emma, 2026-11-10: "I see no preview here")
        (gaiad_dir / "pdf").mkdir(parents=True, exist_ok=True)
        render_page(env, "gaiad/pdf.html", gaiad_dir / "pdf" / "index.html", ctx)

        for ch_num in range(1, 365):
            ch_dir = gaiad_dir / f"{ch_num:03d}"
            ch_dir.mkdir(parents=True, exist_ok=True)
            ch_month = ((ch_num - 1) // 28) + 1
            ch_day = ((ch_num - 1) % 28) + 1
            ch_data = chapters.get(ch_num)
            ch_notes = []
            # Stanzas, numbered from 1, so a passage can be cited as Gaiad N.S and linked as #sS.
            # Each tagged name links to its character page (Emma's backlog item, chosen 2026-10-21: "names in
            # the verse link nowhere"); the tagged text splits into the same stanzas as the plain one.
            ch_stanzas = [link_stanza(s.strip("\n"), genealogy, ch_notes)
                          for s in re.split(r"\n\s*\n", ch_data[2].replace("\r", "")) if s.strip()] if ch_data and ch_data[1] else []
            ch_ctx = {
                **ctx,
                "chapter_num": ch_num,
                "chapter_title": ch_data[0] if ch_data else None,
                "chapter_text": ch_data[1] if ch_data else None,
                "chapter_stanzas": ch_stanzas,
                "chapter_notes": ch_notes,
                "chapter_month": MONTHS[ch_month - 1] if ch_month <= 14 else None,
                "chapter_day": ch_day,
                "prev_chapter": ch_num - 1 if ch_num > 1 else 364,  # the year is a cycle: ch 1 follows ch 364
                "next_chapter": ch_num + 1 if ch_num < 364 else 1,  # Emma: "the final chapter wraps around to the first chapter"
                "further_reading": further_reading.get(ch_num, []) if lang == DEFAULT_LANG else [],
            }
            render_page(env, "gaiad/chapter.html", ch_dir / "index.html", ch_ctx)
            # /gaiad/1/ and /gaiad/01/ redirect to /gaiad/001/ (Emma, 2026-10-29: "Leading zeroes get added so that it
            # reaches a normal length of 3 characters"); a stanza anchor (#s7) is carried across
            target = f"{base}/gaiad/{ch_num:03d}/"
            for short in {str(ch_num), f"{ch_num:02d}"} - {f"{ch_num:03d}"}:
                (gaiad_dir / short).mkdir(parents=True, exist_ok=True)
                (gaiad_dir / short / "index.html").write_text(
                    f'<!DOCTYPE html><html><head><meta charset="UTF-8">'
                    f'<script>window.location.replace({target!r} + window.location.hash);</script>'
                    f'<meta http-equiv="refresh" content="0; url={target}">'
                    f'</head><body></body></html>', encoding="utf-8")

        # ── Character pages (English only for now) ──
        if lang == DEFAULT_LANG and genealogy:
            characters_dir = lang_dir / "gaiad" / "characters"
            characters_dir.mkdir(parents=True, exist_ok=True)
            portraits = load_portraits()

            for char_name, char_data in genealogy.items():
                # Create filename-safe version of character name
                safe_name = re.sub(r'[^a-zA-Z0-9_-]', '', char_name.replace(' ', '_')).lower()
                if not safe_name:
                    safe_name = "unknown"

                char_page_dir = characters_dir / safe_name
                char_page_dir.mkdir(parents=True, exist_ok=True)

                # Build URLs for family members if they exist in genealogy
                father_url = None
                mother_url = None
                child_urls = {}

                if char_data.get("father"):
                    father_safe = re.sub(r'[^a-zA-Z0-9_-]', '', char_data["father"].replace(' ', '_')).lower()
                    if genealogy.get(char_data["father"]):
                        father_url = f"{base}/gaiad/characters/{father_safe}/"

                if char_data.get("mother"):
                    mother_safe = re.sub(r'[^a-zA-Z0-9_-]', '', char_data["mother"].replace(' ', '_')).lower()
                    if genealogy.get(char_data["mother"]):
                        mother_url = f"{base}/gaiad/characters/{mother_safe}/"

                for child in char_data.get("children", []):
                    child_safe = re.sub(r'[^a-zA-Z0-9_-]', '', child.replace(' ', '_')).lower()
                    if genealogy.get(child):
                        child_urls[child] = f"{base}/gaiad/characters/{child_safe}/"

                # Passages: the file's citations (Gaiad chapter.stanza, from the entity resolution) when it
                # has them, with the tags made plain; otherwise the old name search over the chapter lines.
                chapter_passages = {}
                for c in char_data.get("citations", []):
                    plain = FN_RE.sub('', re.sub(r'\{\{[cpx]\|(?:[^}|]*\|)?([^}|]+)\}\}', r'\1', c["line"]))
                    pair = (c["stanza"], plain)
                    if pair not in chapter_passages.setdefault(c["chapter"], []):
                        chapter_passages[c["chapter"]].append(pair)
                for chapter_num in ([] if chapter_passages else char_data.get("chapters_mentioned_in", [])):
                    chapter_file = EPIC_DIR / f"chapter_{chapter_num:03d}.md"
                    if chapter_file.exists():
                        try:
                            with open(chapter_file, 'r', encoding='utf-8') as f:
                                lines = f.readlines()
                            # Find lines containing the character name (case-insensitive)
                            matching_lines = [
                                FN_RE.sub('', line).rstrip() for line in lines
                                if char_name.lower() in line.lower()
                            ]
                            if matching_lines:
                                chapter_passages[chapter_num] = matching_lines
                        except Exception as e:
                            print(f"Warning: Could not read chapter {chapter_num} for {char_name}: {e}")

                char_ctx = {
                    **ctx,
                    "character_name": char_name,
                    "chapters_mentioned_in": char_data.get("chapters_mentioned_in", []),
                    "chapter_passages": chapter_passages,
                    "father": char_data.get("father"),
                    "mother": char_data.get("mother"),
                    "children": char_data.get("children", []),
                    "wiki_qid": char_data.get("wiki_qid"),
                    "father_url": father_url,
                    "mother_url": mother_url,
                    "child_urls": child_urls,
                    # A portrait from scripts/make_portraits.py (Emma, 2026-10-20), by its index of slugs.
                    "portrait_url": f"/static/portraits/{portraits[safe_name]}" if safe_name in portraits else None,
                }

                render_page(env, "gaiad/character.html", char_page_dir / "index.html", char_ctx)

        # ── Section pages ──
        for section in ["scripture", "mythology", "philosophy", "shrines", "longevity", "evolution", "faq", "rituals"]:
            sec_dir = lang_dir / section
            sec_dir.mkdir(parents=True, exist_ok=True)
            render_page(env, f"sections/{section}.html", sec_dir / "index.html", ctx)

        # ── About page (English only; Emma, 2026-10-18: from her ChatGPT conversation of that day) ──
        if lang == "en":
            about_dir = lang_dir / "about"
            about_dir.mkdir(parents=True, exist_ok=True)
            render_page(env, "sections/about.html", about_dir / "index.html", ctx)

        # ── Developer resources page (English only for now) ──
        if lang == "en":
            dev_dir = lang_dir / "dev"
            dev_dir.mkdir(parents=True, exist_ok=True)
            render_page(env, "sections/dev.html", dev_dir / "index.html", ctx)

        # ── GEDCOM download page (English only for now) ──
        # The .ged itself was already written to site_tmp/gedcom/ above.
        if lang == "en":
            gedcom_dir = lang_dir / "gedcom"
            gedcom_dir.mkdir(parents=True, exist_ok=True)
            render_page(env, "sections/gedcom.html", gedcom_dir / "index.html",
                        {**ctx, "gedcom_stats": gedcom_stats})

        # ── Ancestor days: /ancestors/ and /ancestors/<day>/, Horus included (English only) ──
        if lang == "en":
            anc_dir = lang_dir / "ancestors"
            anc_days = []
            for doy in range(1, 372):
                mn, dn = ((doy - 1) // 28 + 1, (doy - 1) % 28 + 1) if doy <= 364 else (14, doy - 364)
                m = MONTHS[mn - 1]
                entry = _ANCESTOR_DAYS.get(str(doy), {})
                anc_days.append({
                    "doy": doy, "month_num": mn, "day_num": dn,
                    "month": m["id"].capitalize(), "symbol": m["symbol"],
                    "births": entry.get("births", []), "deaths": entry.get("deaths", []),
                })
            render_page(env, "sections/ancestors.html", anc_dir / "index.html",
                        {**ctx, "ancestor_days": anc_days})
            for i, aday in enumerate(anc_days):
                render_page(env, "sections/ancestor-day.html",
                            anc_dir / str(aday["doy"]) / "index.html",
                            {**ctx, "aday": aday,
                             "prev_day": anc_days[i - 1],
                             "next_day": anc_days[(i + 1) % len(anc_days)]})

        # ── Fudoki / Hallowings pages (English only for now) ──
        if lang == "en" and fudoki_divisions:
            fudoki_dir = lang_dir / "fudoki"
            fudoki_dir.mkdir(parents=True, exist_ok=True)
            good_fudoki_realms = [r for r in fudoki_divisions if r.get("good_fudoki")]
            render_page(env, "sections/fudoki.html", fudoki_dir / "index.html",
                        {**ctx, "realms": good_fudoki_realms})

            root_map_dir = lang_dir / "map"
            root_map_dir.mkdir(parents=True, exist_ok=True)
            render_page(env, "sections/fudoki-map.html", root_map_dir / "index.html",
                        {**ctx, "realms": fudoki_divisions})

            map_dir = fudoki_dir / "map"
            map_dir.mkdir(parents=True, exist_ok=True)
            # Keep legacy URL working, but make /map/ canonical.
            (map_dir / "index.html").write_text(
                "<!doctype html><html><head>"
                "<meta charset='utf-8'>"
                "<meta http-equiv='refresh' content='0; url=/map/'>"
                "<script>window.location.replace('/map/');</script>"
                "</head><body>Redirecting to <a href='/map/'>/map/</a>...</body></html>",
                encoding="utf-8",
            )
            for realm in fudoki_divisions:
                realm_dir = fudoki_dir / (realm.get("slug") or realm["qid"])
                realm_dir.mkdir(parents=True, exist_ok=True)
                render_page(env, "sections/fudoki-detail.html", realm_dir / "index.html",
                            {**ctx, "realm": realm})

    # English homepage is the site root (no separate language selector page needed).

    # (iCal files are generated earlier now, before the pages: see "Generate iCal files" near the GEDCOM export.)

    # Generate RSS feed for daily Gaiad readings
    print("\nGenerating RSS feed...")
    generate_rss_feed(SITE_TMP_DIR, chapters)

    # Write CNAME for GitHub Pages custom domain
    (SITE_TMP_DIR / "CNAME").write_text("order.life\n")

    # Write custom 404 page for GitHub Pages
    shutil.copy(TEMPLATES_DIR / "404.html", SITE_TMP_DIR / "404.html")

    # order.life/artifact.pdf (Emma, 2026-10-18): the briefing on Lifeism and its traditions, written for ChatGPT.
    # Built locally from docs/artifact.md with pandoc + Typst (CI has no CJK fonts), so the PDF itself is committed.
    shutil.copy(SCRIPT_DIR / "docs" / "artifact.pdf", SITE_TMP_DIR / "artifact.pdf")

    # Swap temp build into place
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR, ignore_errors=True)
    shutil.move(str(SITE_TMP_DIR), str(SITE_DIR))

    print(f"\nBuild complete! Output in {SITE_DIR}")
    total = sum(1 for _ in SITE_DIR.rglob("*.html"))
    print(f"Total HTML pages generated: {total}")


def render_page(env, template_name, output_path, context):
    """Render a Jinja2 template to a file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if "lang" in context and "path_suffix" not in context:
            # Compute language-switcher path suffix from the output path.
            # NOTE: we build into SITE_TMP_DIR and later swap to SITE_DIR, so the
            # output may not live under SITE_DIR at render time.
            lang = context["lang"]
            if lang == DEFAULT_LANG:
                lang_root_candidates = [SITE_DIR, SITE_TMP_DIR]
            else:
                lang_root_candidates = [
                    SITE_DIR / lang,
                    SITE_TMP_DIR / lang,
                ]
            for lang_root in lang_root_candidates:
                try:
                    rel = output_path.relative_to(lang_root)
                except ValueError:
                    continue

                if rel.name == "index.html":
                    parent = rel.parent.as_posix()
                    if parent == ".":
                        path_suffix = "/"
                    else:
                        path_suffix = "/" + parent.strip("/") + "/"
                else:
                    path_suffix = "/" + rel.as_posix()

                context = {**context, "path_suffix": path_suffix}
                break
        template = env.get_template(template_name)
        html = template.render(**context)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)
    except Exception as e:
        print(f"  ERROR rendering {template_name}: {e}")


if __name__ == "__main__":
    build_site()
