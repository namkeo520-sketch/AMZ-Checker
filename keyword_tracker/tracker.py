"""Validate authorized search snapshots for pages 1–3 and compare observations."""

import argparse
import csv
import json
import logging
import math
import re
from datetime import datetime
from pathlib import Path

PAGES = (1, 2, 3)
PLACEMENTS = ("organic", "sponsored", "unknown")
ASIN_RE = re.compile(r"[A-Z0-9]{10}")
FIELDS = (
    "keyword", "marketplace", "market_context", "source", "captured_at",
    "page", "position", "observed_position", "placement", "placement_rank",
    "asin", "seller", "seller_id", "brand", "title", "product_url", "image_url", "price",
    "currency", "bsr", "bsr_category", "rating", "review_count",
)
META = ("keyword", "marketplace", "market_context", "source", "captured_at")
CHANGE_FIELDS = (
    "keyword", "asin", "placement", "status", "previous_page", "current_page",
    "previous_position", "current_position", "previous_rank", "current_rank",
    "rank_change",
)


def fail(message):
    raise ValueError(message)


def nonempty(value, field):
    if not isinstance(value, str) or not value.strip():
        fail(f"{field}: expected nonempty text")
    return value.strip()


def integer(value, field, minimum=1):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        fail(f"{field}: expected integer >= {minimum}")
    return value


def numeric(value, field, minimum=0, maximum=None):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < minimum
            or (maximum is not None and value > maximum)):
        fail(f"{field}: invalid numeric value")
    return value


def capture_time(value):
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        fail("captured_at: expected ISO 8601 datetime with timezone")
    if timestamp.tzinfo is None:
        fail("captured_at: timezone required")
    return timestamp


def validate_snapshot(raw):
    """Only complete, explicit page coverage can be compared safely."""
    if not isinstance(raw, dict) or type(raw.get("schema_version")) is not int or raw["schema_version"] != 1:
        fail("snapshot must be an object with schema_version 1")
    meta = {field: nonempty(raw.get(field), field) for field in META}
    if meta["marketplace"] != "US":
        fail("marketplace: only US is supported")
    capture_time(meta["captured_at"])
    pages = raw.get("pages")
    if not isinstance(pages, list):
        fail("pages: expected list")

    page_rows = {}
    for page_data in pages:
        if not isinstance(page_data, dict):
            fail("pages: each entry must be an object")
        page = integer(page_data.get("page"), "page")
        if page not in PAGES or page in page_rows:
            fail("pages: each of pages 1, 2 and 3 must occur exactly once")
        if page_data.get("status") != "complete":
            fail(f"page {page}: not complete; do not infer missing products")
        results = page_data.get("results")
        if not isinstance(results, list):
            fail(f"page {page}: results must be a list")

        rows, positions = [], set()
        for result in results:
            if not isinstance(result, dict):
                fail(f"page {page}: each result must be an object")
            position = integer(result.get("position"), "position")
            if position in positions:
                fail(f"page {page}: duplicate position {position}")
            positions.add(position)
            asin = nonempty(result.get("asin"), "asin").upper()
            if not ASIN_RE.fullmatch(asin):
                fail("asin: expected 10 alphanumeric characters")
            placement = result.get("placement")
            if placement not in PLACEMENTS:
                fail("placement: expected organic, sponsored or unknown")
            row = {**meta, "page": page, "position": position,
                   "placement": placement, "asin": asin}
            for field in ("seller", "seller_id", "brand", "title", "product_url", "image_url",
                          "currency", "bsr_category"):
                value = result.get(field)
                row[field] = None if value is None else nonempty(value, field)
            for field in ("bsr", "review_count"):
                value = result.get(field)
                row[field] = None if value is None else integer(
                    value, field, 0 if field == "review_count" else 1)
            for field, maximum in (("price", None), ("rating", 5)):
                value = result.get(field)
                row[field] = None if value is None else numeric(
                    value, field, maximum=maximum)
            if row["price"] is not None and row["currency"] != "USD":
                fail("price: currency USD is required for US observations")
            if row["bsr"] is not None and not row["bsr_category"]:
                fail("bsr: category is required")
            rows.append(row)
        page_rows[page] = sorted(rows, key=lambda row: row["position"])

    if set(page_rows) != set(PAGES):
        fail("pages: explicit complete coverage of pages 1, 2 and 3 required")
    ranks = {placement: 0 for placement in PLACEMENTS}
    rows = [row for page in PAGES for row in page_rows[page]]
    for observed, row in enumerate(rows, 1):
        placement = row["placement"]
        ranks[placement] += 1
        row["observed_position"] = observed
        row["placement_rank"] = (
            None if placement == "unknown" else ranks[placement])
    return {"meta": meta, "rows": rows}


def compare(previous, current):
    """Compare best observed occurrence per ASIN and placement, not sales."""
    old, new = previous["meta"], current["meta"]
    for field in ("keyword", "marketplace", "market_context", "source"):
        if old[field] != new[field]:
            fail(f"cannot compare snapshots: {field} differs")
    if capture_time(old["captured_at"]) >= capture_time(new["captured_at"]):
        fail("previous snapshot must be older than current snapshot")

    def best(snapshot):
        selected = {}
        for row in snapshot["rows"]:
            selected.setdefault((row["asin"], row["placement"]), row)
        return selected

    before, after = best(previous), best(current)
    changes = []
    for asin, placement in sorted(before.keys() | after.keys()):
        a = before.get((asin, placement))
        b = after.get((asin, placement))
        rank_a = a["placement_rank"] if a else None
        rank_b = b["placement_rank"] if b else None
        delta = rank_a - rank_b if rank_a is not None and rank_b is not None else None
        if a is None:
            status = "newly_observed"
        elif b is None:
            status = "not_observed"
        elif delta is None:
            status = "rank_unknown"
        elif delta > 0:
            status = "improved"
        elif delta < 0:
            status = "declined"
        else:
            status = "unchanged"
        changes.append(dict(
            keyword=new["keyword"], asin=asin, placement=placement, status=status,
            previous_page=a["page"] if a else None, current_page=b["page"] if b else None,
            previous_position=a["position"] if a else None,
            current_position=b["position"] if b else None,
            previous_rank=rank_a, current_rank=rank_b, rank_change=delta,
        ))
    return changes


def csv_safe(value):
    # Avoid executable spreadsheet formulas in imported, untrusted text.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_safe(row.get(field)) for field in fields})


def read_snapshot(path):
    return validate_snapshot(json.loads(Path(path).read_text(encoding="utf-8")))


def generate_report(current, previous, output):
    changes = compare(previous, current) if previous is not None else []
    rows = current["rows"]
    output = Path(output)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        fail("output must be a new or empty directory to protect reports")
    output.mkdir(parents=True, exist_ok=True)
    asins = {r["asin"] for r in rows}
    old_asins = {r["asin"] for r in previous["rows"]} if previous is not None else set()
    summary = {
        **current["meta"],
        "pages": {str(p): sum(r["page"] == p for r in rows) for p in PAGES},
        "results": len(rows),
        "unique_asins": len(asins),
        "newly_observed_asins": len(asins - old_asins) if previous is not None else None,
        "not_observed_asins": len(old_asins - asins) if previous is not None else None,
        "placement_counts": {p: sum(r["placement"] == p for r in rows) for p in PLACEMENTS},
        "comparison": previous is not None,
        "changes": {s: sum(r["status"] == s for r in changes)
                    for s in ("newly_observed", "not_observed", "improved",
                              "declined", "unchanged", "rank_unknown")},
        "demo": current["meta"]["source"] == "demo_fixture",
    }
    write_csv(output / "results.csv", rows, FIELDS)
    write_csv(output / "changes.csv", changes, CHANGE_FIELDS)
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False,
                                                    indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", required=True, help="Authorized source JSON snapshot")
    parser.add_argument("--previous", help="Earlier comparable JSON snapshot")
    parser.add_argument("--output", required=True, help="New or empty private report directory")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    try:
        current = read_snapshot(args.current)
        previous = read_snapshot(args.previous) if args.previous else None
        result = generate_report(current, previous, args.output)
        logging.info("Report created: %d observations across pages 1–3",
                     result["results"])
        return 0
    except (ValueError, OSError, TypeError) as error:
        logging.error("Report not completed: %s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
