"""Build one offline sales report from an explicitly dropped local CSV."""
import csv
import io
import json
import re
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from .apps import Clarify

LIMIT = 8 * 1024 * 1024


def accepts(path):
    return (path.is_absolute() and path.suffix.lower() == ".csv"
            and not str(path).startswith(("\\\\", "//")))


def requested(text):
    return bool(re.fullmatch(
        r"(?:(?:hey |ok )?(?:planet|प्लैनेट|प्लेनेट)[ ,।]+)?"
        r"(?:(?:please|create|build|generate|make|show|a|me|my|the|is|iss|this|from|file|csv|ka|se|sales|interactive|"
        r"इस|फ़ाइल|फाइल|का|से|सीएसवी|सेल्स|एक|ek)[ ,.-]+)*"
        r"(?:report|dashboard|रिपोर्ट|डैशबोर्ड)(?: (?:please|banao|bana do|dikhao|बना दो|बनाओ|दिखाओ))?[!.।?]*",
        text.strip(), re.I))


def aggregate(source):
    if not accepts(source) or not source.is_file():
        raise Clarify("Drop a local sales CSV onto Planet.")
    with source.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise Clarify("Choose a sales CSV under 8 MB.")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    header = [s.strip().lower() for s in next(reader, [])]
    if any(header.count(k) != 1 for k in ("date", "city", "product")) or header.count("units") > 1:
        raise Clarify("Include Date, City and Product columns. Units is optional.")
    by_day = defaultdict(Counter)
    products, cities, days = set(), set(), set()
    for row in reader:
        if not row:
            continue
        try:
            if len(row) != len(header):
                raise ValueError()
            data = dict(zip(header, (s.strip() for s in row)))
            day = date.fromisoformat(data["date"]).isoformat()
            product, city = data["product"], data["city"]
            units = int(data.get("units", "1"))
            if not (0 < len(product) <= 48 and 0 < len(city) <= 40 and 1 <= units <= 1000000):
                raise ValueError()
        except ValueError:
            raise Clarify(f"Check line {reader.line_num}. Use YYYY-MM-DD, city, product and positive whole units.")
        days.add(day)
        cities.add(city)
        products.add(product)
        if len(days) > 366 or len(products) > 30 or len(cities) > 30:
            raise Clarify("Limit the report to 366 days, 30 cities and 30 products.")
        by_day[(day, city)][product] += units
    if not by_day:
        raise Clarify("No sales rows found.")
    return [[day, city, dict(items)] for (day, city), items in sorted(by_day.items())]


def create(source):
    source = Path(source)
    try:
        rows = aggregate(source)
        payload = json.dumps(rows, ensure_ascii=True).replace("<", "\\u003c")
        page = Path(__file__).with_name("sales_report.html").read_text(encoding="utf-8")
        page = page.replace("/*SALES_DATA*/", payload)
        for n in range(1, 1001):
            suffix = "" if n == 1 else f" ({n})"
            dest = source.with_name(f"{source.stem} report{suffix}.html")
            try:
                with dest.open("x", encoding="utf-8") as out:
                    out.write(page)
                return dest
            except FileExistsError:
                continue
    except (UnicodeError, csv.Error):
        raise Clarify("Use a comma-separated CSV saved as UTF-8.")
    except OSError:
        raise Clarify("Check that Planet can read the CSV and save a report beside it.")
    raise Clarify("Too many reports with the same name. Try another folder.")

