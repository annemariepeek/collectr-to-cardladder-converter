import json
import math
import os
import re
from pathlib import Path
from typing import Dict, Tuple
import requests

import pandas as pd
from pokemontcgsdk import Card, Set, RestClient

from input.collectr_set_name_to_api_set_id import COLLECTR_SET_NAME_TO_API_SET_ID
from input.manual_card_overrides import MANUAL_CARD_OVERRIDES
from input.mtg import MTG_SETS, SCRYFALL_SET_NAME_TO_CODE
from input.special_card_id_candidates import SPECIAL_CARD_ID_CANDIDATES
from input.unmatched_set_name_to_year import UNMATCHED_SET_NAME_TO_YEAR

def clean_mtg_name(product_name: str) -> str:
    name = str(product_name).strip()

    name = re.sub(r"\s+\(Borderless\)", "", name)
    name = re.sub(r"\s+\(Surge Foil\)", "", name)
    name = re.sub(r"\s+\(Showcase\)", "", name)
    name = re.sub(r"\s+\(\d+\)", "", name)

    return name.strip()


def get_scryfall_image(card: dict) -> str:
    if "image_uris" in card:
        return card["image_uris"].get("large") or card["image_uris"].get("normal") or ""

    if "card_faces" in card and card["card_faces"]:
        face = card["card_faces"][0]
        image_uris = face.get("image_uris", {})
        return image_uris.get("large") or image_uris.get("normal") or ""

    return ""


def fetch_scryfall_card_data(row) -> tuple[dict, str, list[str]]:
    set_name = str(row["Set"]).strip()
    set_code = SCRYFALL_SET_NAME_TO_CODE.get(set_name, "")
    collector_number = normalize_number(row["Card Number"])
    clean_name = clean_mtg_name(row["Product Name"])

    attempts = []

    if set_code and collector_number:
        attempts.append({
            "type": "named-set-number",
            "url": f"https://api.scryfall.com/cards/{set_code}/{collector_number}",
            "params": {},
        })

    if clean_name and set_code:
        attempts.append({
            "type": "search-name-set",
            "url": "https://api.scryfall.com/cards/search",
            "params": {
                "q": f'!"{clean_name}" set:{set_code}',
                "unique": "prints",
            },
        })

    if clean_name:
        attempts.append({
            "type": "search-name",
            "url": "https://api.scryfall.com/cards/search",
            "params": {
                "q": f'!"{clean_name}"',
                "unique": "prints",
            },
        })

    errors = []

    for attempt in attempts:
        try:
            response = requests.get(
                attempt["url"],
                params=attempt["params"],
                timeout=20,
                headers={"User-Agent": "collection-card-ladder/1.0"},
            )

            if response.status_code != 200:
                errors.append(f"{attempt['type']}: HTTP {response.status_code} {response.text[:200]}")
                continue

            payload = response.json()

            if payload.get("object") == "card":
                card = payload
            else:
                cards = payload.get("data", [])
                if not cards:
                    errors.append(f"{attempt['type']}: no results")
                    continue
                card = cards[0]

            image = get_scryfall_image(card)

            if not image:
                errors.append(f"{attempt['type']}: found card but no image")
                continue

            card_id = card.get("id", "")

            return (
                {
                    "card_id": card_id,
                    "name": card.get("name", ""),
                    "image": image,
                },
                card_id,
                [
                    f"{a['type']} {a['url']} {a['params']}"
                    for a in attempts
                ],
            )

        except Exception as exc:
            errors.append(f"{attempt['type']}: {repr(exc)}")

    raise RuntimeError(" | ".join(errors))


def is_blank(value) -> bool:
    return (
        value is None
        or (isinstance(value, float) and math.isnan(value))
        or str(value).strip() == ""
    )


def normalize_text(value) -> str:
    if is_blank(value):
        return ""
    return str(value).strip().lower()


def manual_key(set_name, card_number, product_name) -> str:
    return f"{str(set_name).strip()}|{str(card_number).strip()}|{str(product_name).strip()}"


def get_manual_override_key(row, resolved_set_id: str):
    product_name = str(row["Product Name"]).strip()
    card_number = str(row["Card Number"]).strip()
    set_name = str(row["Set"]).strip()

    possible_keys = [
        (str(resolved_set_id).strip(), product_name, card_number),
        (set_name, product_name, card_number),
    ]

    for key in possible_keys:
        if key in MANUAL_CARD_OVERRIDES:
            return key

    return None


def normalize_number(card_number) -> str:
    if is_blank(card_number):
        return ""

    raw = str(card_number).strip()
    front = raw.split("/")[0].strip()

    if front.isdigit():
        return str(int(front))

    match = re.match(r"^([A-Za-z]*)(0*)(\d+)([A-Za-z]*)$", front)
    if match:
        prefix, _, num, suffix = match.groups()
        return f"{prefix}{int(num)}{suffix}"

    return front


def alternate_card_numbers(card_number) -> list[str]:
    if is_blank(card_number):
        return []

    raw = str(card_number).strip()
    front = raw.split("/")[0].strip()
    normalized = normalize_number(card_number)

    candidates = []
    for value in [normalized, front]:
        if value and value not in candidates:
            candidates.append(value)

    return candidates


def normalize_condition(grade, card_condition) -> str:
    grade = "" if is_blank(grade) else str(grade).strip()
    card_condition = "" if is_blank(card_condition) else str(card_condition).strip()

    if grade and grade.lower() != "ungraded":
        return grade

    return card_condition


def extract_year(release_date: str) -> str:
    if not release_date:
        return ""

    release_date = str(release_date).strip()
    return release_date[:4] if len(release_date) >= 4 and release_date[:4].isdigit() else ""


def get_fallback_year(set_name: str) -> str:
    fallback = UNMATCHED_SET_NAME_TO_YEAR.get(str(set_name).strip())
    return "" if fallback is None else str(fallback).strip()


def get_card_image_url(card_obj) -> str:
    images = getattr(card_obj, "images", None)
    if not images:
        return ""

    return getattr(images, "large", "") or getattr(images, "small", "") or ""


def load_json_file(path: str) -> dict:
    file_path = Path(path)
    if not file_path.exists():
        return {}

    with file_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json_file(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)


def should_refetch_cached_card(cache_entry: dict) -> bool:
    if not cache_entry:
        return True

    image = str(cache_entry.get("image", "")).strip()
    error = str(cache_entry.get("error", "")).strip()

    return image == "" or error != ""


def get_set_maps() -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str]]:
    all_sets = Set.all()
    print(f"Fetched {len(all_sets)} sets from API")

    set_name_to_id = {}
    set_name_to_year = {}
    set_id_to_year = {}

    for s in all_sets:
        set_name = getattr(s, "name", None)
        set_id = getattr(s, "id", None)
        release_date = getattr(s, "releaseDate", "")

        if not set_name or not set_id:
            continue

        year = extract_year(release_date)
        set_name_to_id[normalize_text(set_name)] = set_id
        set_name_to_year[normalize_text(set_name)] = year
        set_id_to_year[set_id] = year

    return set_name_to_id, set_name_to_year, set_id_to_year


def resolve_set(set_name, set_name_to_id, set_name_to_year, set_id_to_year):
    raw_set_name = "" if is_blank(set_name) else str(set_name).strip()
    normalized = normalize_text(raw_set_name)

    resolved_set_id = ""
    year = ""
    used_manual_set_id = False
    used_fallback_year = False

    if normalized in set_name_to_id:
        resolved_set_id = set_name_to_id[normalized]
        year = set_name_to_year.get(normalized, "")

    if not resolved_set_id and raw_set_name in COLLECTR_SET_NAME_TO_API_SET_ID:
        resolved_set_id = COLLECTR_SET_NAME_TO_API_SET_ID[raw_set_name]
        year = set_id_to_year.get(resolved_set_id, "")
        used_manual_set_id = True

    if not year:
        fallback_year = get_fallback_year(raw_set_name)
        if fallback_year:
            year = fallback_year
            used_fallback_year = True

    return resolved_set_id, year, used_manual_set_id, used_fallback_year


def reduce_card_obj(card_id: str, card_obj) -> dict:
    return {
        "card_id": card_id,
        "name": getattr(card_obj, "name", ""),
        "image": get_card_image_url(card_obj),
    }


def get_special_card_ids(set_id, product_name, card_number) -> list[str]:
    if not set_id:
        return []

    key = (
        str(set_id).strip(),
        str(product_name).strip(),
        str(card_number).strip(),
    )

    return SPECIAL_CARD_ID_CANDIDATES.get(key, [])


def build_candidate_card_ids(row, resolved_set_id: str) -> tuple[list[str], bool]:
    candidate_card_ids = []
    used_special_card_id = False

    override_key = manual_key(row["Set"], row["Card Number"], row["Product Name"])
    override_value = manual_card_id_overrides.get(override_key)

    if override_value:
        if isinstance(override_value, str):
            return [override_value], True
        return list(override_value), True

    special_ids = get_special_card_ids(
        resolved_set_id,
        row["Product Name"],
        row["Card Number"],
    )

    if special_ids:
        used_special_card_id = True
        candidate_card_ids.extend(special_ids)

    if resolved_set_id:
        for card_number in alternate_card_numbers(row["Card Number"]):
            candidate_card_id = f"{resolved_set_id}-{card_number}"
            if candidate_card_id not in candidate_card_ids:
                candidate_card_ids.append(candidate_card_id)

    return candidate_card_ids, used_special_card_id


def fetch_card_data_with_candidates(card_ids: list[str]) -> tuple[dict, str]:
    errors = []

    for card_id in card_ids:
        try:
            card_obj = Card.find(card_id)
            card_data = reduce_card_obj(card_id, card_obj)

            if not card_data["image"]:
                errors.append(f"{card_id}: found card but no image URL")
                continue

            return card_data, card_id
        except Exception as exc:
            errors.append(f"{card_id}: {repr(exc)}")

    raise RuntimeError(" | ".join(errors))

def fetch_pokemon_card_by_search(row, resolved_set_id: str) -> tuple[dict, str]:
    name = str(row["Product Name"]).strip()
    number = normalize_number(row["Card Number"])

    queries = []

    if resolved_set_id and number:
        queries.append(f'set.id:{resolved_set_id} number:{number}')

    if resolved_set_id and name:
        queries.append(f'set.id:{resolved_set_id} name:"{name}"')

    if name:
        queries.append(f'name:"{name}"')

    errors = []

    for query in queries:
        try:
            cards = Card.where(q=query)

            if not cards:
                errors.append(f"{query}: no results")
                continue

            card_obj = cards[0]
            card_id = getattr(card_obj, "id", "")
            card_data = reduce_card_obj(card_id, card_obj)

            if not card_data["image"]:
                errors.append(f"{query}: found card but no image")
                continue

            return card_data, card_id

        except Exception as exc:
            errors.append(f"{query}: {repr(exc)}")

    raise RuntimeError(" | ".join(errors))