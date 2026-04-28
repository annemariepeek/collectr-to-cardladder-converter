import os
import sys

import pandas as pd
from pokemontcgsdk import RestClient

from helpers import build_candidate_card_ids, fetch_card_data_with_candidates, fetch_pokemon_card_by_search, fetch_scryfall_card_data, get_manual_override_key, get_set_maps, load_json_file, manual_key, normalize_condition, normalize_number, resolve_set, save_json_file, should_refetch_cached_card
from input.manual_card_overrides import MANUAL_CARD_OVERRIDES
from input.mtg import MTG_SETS

INPUT_FILE = "export_dylan_collection.csv"
OUTPUT_FILE = "card_ladder.csv"
CACHE_FILE = "pokemon_card_cache.json"
UNMATCHED_CARDS_FILE = "unmatched_cards.csv"
FAILED_FETCHES_FILE = "failed_card_fetches.csv"

api_key = os.environ.get("POKEMONTCG_API_KEY")
if api_key:
    RestClient.configure(api_key)
    print("Using Pokemon TCG API key")
else:
    print("No Pokemon TCG API key found. Continuing without one.")


API_UNSUPPORTED_MANUAL_CARDS = set(MANUAL_CARD_OVERRIDES.keys())

# Optional manual image overrides for cards that do not exist in pokemontcgsdk.
# Key format: "Set|Card Number|Product Name"
manual_image_url_overrides = {
    # Example:
    # "Miscellaneous Cards & Products|205/165|Mew ex (151 Metal Card)": "https://...",
}

manual_card_id_overrides = {
    # Example:
    # "Celebrations: Classic Collection|15/102|Venusaur": ["cel25c-15_A", "cel25c-15"],
}



def main():
    psa_grade = sys.argv[1] if len(sys.argv) > 1 else "9"
    quality_value = f"PSA {psa_grade}"
    df = pd.read_csv(INPUT_FILE)

    required_columns = [
        "Category",
        "Set",
        "Product Name",
        "Card Number",
        "Variance",
        "Grade",
        "Card Condition",
        "Average Cost Paid",
        "Quantity",
        "Date Added",
        "Notes",
    ]

    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns in {INPUT_FILE}: {missing}")

    if "Rarity" not in df.columns:
        df["Rarity"] = ""

    market_price_col = next((c for c in df.columns if c.startswith("Market Price")), None)
    if not market_price_col:
        raise ValueError("Could not find a 'Market Price ...' column.")

    set_name_to_id, set_name_to_year, set_id_to_year = get_set_maps()
    card_cache = load_json_file(CACHE_FILE)

    resolved_set_ids = []
    years = []
    used_manual_set_ids = []
    used_fallback_years = []
    used_special_card_ids = []
    api_card_ids = []
    candidate_card_ids_by_row = []

    # Build row-level card IDs / candidates
    for _, row in df.iterrows():
        set_name = str(row["Set"]).strip()

        resolved_set_id, year, used_manual_set_id, used_fallback_year = resolve_set(
            row["Set"],
            set_name_to_id,
            set_name_to_year,
            set_id_to_year,
        )

        used_special_card_id = False

        override_key = get_manual_override_key(row, resolved_set_id)

        if override_key in MANUAL_CARD_OVERRIDES:
            override = MANUAL_CARD_OVERRIDES[override_key]
            candidate_card_ids = [override["id"]]
            used_special_card_id = True
            year = override.get("year", year)

        elif set_name in MTG_SETS:
            candidate_card_ids = [
                f"mtg:{manual_key(row['Set'], row['Card Number'], row['Product Name'])}"
            ]

        else:
            candidate_card_ids, used_special_card_id = build_candidate_card_ids(
                row,
                resolved_set_id,
            )

        api_card_id = candidate_card_ids[0] if candidate_card_ids else ""

        resolved_set_ids.append(resolved_set_id)
        years.append(year)
        used_manual_set_ids.append(used_manual_set_id)
        used_fallback_years.append(used_fallback_year)
        used_special_card_ids.append(used_special_card_id)
        api_card_ids.append(api_card_id)
        candidate_card_ids_by_row.append(candidate_card_ids)

    card_id_to_source_rows = {}

    for idx, candidate_card_ids in enumerate(candidate_card_ids_by_row):
        if not candidate_card_ids:
            continue

        primary_card_id = candidate_card_ids[0]

        card_id_to_source_rows.setdefault(primary_card_id, []).append({
            "Row Index": idx,
            "Set": df.loc[idx, "Set"],
            "Product Name": df.loc[idx, "Product Name"],
            "Card Number": df.loc[idx, "Card Number"],
            "Rarity": df.loc[idx, "Rarity"],
            "Variance": df.loc[idx, "Variance"],
            "Candidate Card IDs": ", ".join(candidate_card_ids),
        })

    unique_primary_card_ids = sorted({cid for cid in api_card_ids if cid})

    missing_from_cache = [
        cid
        for cid in unique_primary_card_ids
        if should_refetch_cached_card(card_cache.get(cid, {}))
    ]

    print(f"Unique primary API card IDs: {len(unique_primary_card_ids)}")
    print(
        f"Cards already cached with images: "
        f"{len(unique_primary_card_ids) - len(missing_from_cache)}"
    )
    print(f"Cards to fetch or retry from API: {len(missing_from_cache)}")
    print(f"Rows using special card ID map: {sum(used_special_card_ids)}")
    print(f"MTG/Scryfall rows: {sum(1 for cid in api_card_ids if str(cid).startswith('mtg:'))}")

    failed_fetches = []

    primary_to_candidates = {
        candidate_ids[0]: candidate_ids
        for candidate_ids in candidate_card_ids_by_row
        if candidate_ids
    }

    for i, primary_card_id in enumerate(missing_from_cache, start=1):
        source_rows = card_id_to_source_rows.get(primary_card_id, [])
        source_row = source_rows[0] if source_rows else None

        override_key = None
        if source_row:
            row_index = source_row["Row Index"]
            override_key = get_manual_override_key(df.iloc[row_index], resolved_set_ids[row_index])

        if override_key in API_UNSUPPORTED_MANUAL_CARDS:
            override = MANUAL_CARD_OVERRIDES[override_key]

            card_cache[primary_card_id] = {
                "card_id": override["id"],
                "matched_card_id": override["id"],
                "name": source_row["Product Name"] if source_row else "",
                "image": override.get("image_url", ""),
                "candidates_tried": [override["id"]],
                "source": "manual_override",
                "error": "",
            }

            print(
                f"[{i}/{len(missing_from_cache)}] "
                f"Skipped API/manual override {primary_card_id}"
            )

            save_json_file(CACHE_FILE, card_cache)
            continue

        try:
            if primary_card_id.startswith("mtg:") and source_row:
                row_index = source_row["Row Index"]
                row = df.iloc[row_index]

                card_data, matched_card_id, candidates_tried = fetch_scryfall_card_data(row)

                card_cache[primary_card_id] = {
                    **card_data,
                    "matched_card_id": matched_card_id,
                    "candidates_tried": candidates_tried,
                    "source": "scryfall",
                    "error": "",
                }

                print(
                    f"[{i}/{len(missing_from_cache)}] "
                    f"Cached MTG/Scryfall {primary_card_id} as {matched_card_id}"
                )

            else:
                candidate_ids = primary_to_candidates.get(primary_card_id, [primary_card_id])

                try:
                    card_data, matched_card_id = fetch_card_data_with_candidates(candidate_ids)

                except Exception:
                    if not source_row:
                        raise

                    row_index = source_row["Row Index"]
                    row = df.iloc[row_index]
                    resolved_set_id = resolved_set_ids[row_index]

                    card_data, matched_card_id = fetch_pokemon_card_by_search(
                        row,
                        resolved_set_id,
                    )

                card_cache[primary_card_id] = {
                    **card_data,
                    "matched_card_id": matched_card_id,
                    "candidates_tried": candidate_ids,
                    "source": "pokemontcgsdk",
                    "error": "",
                }

                print(
                    f"[{i}/{len(missing_from_cache)}] "
                    f"Cached Pokémon {primary_card_id} as {matched_card_id}"
                )

        except Exception as exc:
            error_text = repr(exc)
            candidate_ids = primary_to_candidates.get(primary_card_id, [primary_card_id])

            card_cache[primary_card_id] = {
                "card_id": primary_card_id,
                "matched_card_id": "",
                "name": "",
                "image": "",
                "candidates_tried": candidate_ids,
                "source": "scryfall" if primary_card_id.startswith("mtg:") else "pokemontcgsdk",
                "error": error_text,
            }

            for failed_source_row in card_id_to_source_rows.get(primary_card_id, []):
                failed_fetches.append({
                    "API Card ID": primary_card_id,
                    "Set": failed_source_row["Set"],
                    "Product Name": failed_source_row["Product Name"],
                    "Card Number": failed_source_row["Card Number"],
                    "Rarity": failed_source_row["Rarity"],
                    "Variance": failed_source_row["Variance"],
                    "Candidate Card IDs": failed_source_row["Candidate Card IDs"],
                    "Error": error_text,
                })

            print(f"[{i}/{len(missing_from_cache)}] Failed {primary_card_id}: {error_text}")

        save_json_file(CACHE_FILE, card_cache)

    image_urls = []

    for idx, card_id in enumerate(api_card_ids):
        row = df.loc[idx]
        override_key = get_manual_override_key(row, resolved_set_ids[idx])
        manual_image_key = manual_key(row["Set"], row["Card Number"], row["Product Name"])
        manual_image = manual_image_url_overrides.get(manual_image_key, "")

        if override_key in MANUAL_CARD_OVERRIDES:
            image_urls.append(MANUAL_CARD_OVERRIDES[override_key].get("image_url", ""))
        elif manual_image:
            image_urls.append(manual_image)
        elif card_id:
            image_urls.append(card_cache.get(card_id, {}).get("image", ""))
        else:
            image_urls.append("")

    output = pd.DataFrame()
    output["Date Purchased"] = df["Date Added"]
    output["Quantity"] = df["Quantity"]
    output["Player"] = df["Product Name"]
    output["Year"] = years
    output["Set"] = df["Set"]
    output["Variation"] = df["Variance"]
    output["Number"] = df["Card Number"].apply(normalize_number)
    output["Category"] = df["Category"]
    output["Condition"] = df.apply(
    lambda row: normalize_condition(row["Grade"], row["Card Condition"]),
    axis=1,
)
    output["Quality"] = quality_value
    output["Slab Serial #"] = ""
    output["Investment"] = df["Average Cost Paid"]
    output["Estimated Value"] = df[market_price_col]
    output["Ladder ID"] = ""
    output["Query"] = ""
    output["Notes"] = df["Notes"].fillna("")
    output["Tags"] = ""
    output["Date Sold"] = ""
    output["Sold Price"] = ""
    output["Image"] = image_urls
    output["Back Image"] = ""

    output["Resolved Set ID"] = resolved_set_ids
    output["API Card ID"] = api_card_ids
    output["Used Manual Set ID"] = used_manual_set_ids
    output["Used Fallback Year"] = used_fallback_years
    output["Used Special Card ID"] = used_special_card_ids

    output.to_csv(f"{OUTPUT_FILE.rstrip('.csv')}_psa_{psa_grade}.csv", index=False)

    missing_year_mask = output["Year"].astype(str).str.strip() == ""
    missing_image_mask = output["Image"].astype(str).str.strip() == ""
    unmatched_mask = missing_year_mask | missing_image_mask

    unmatched_report = df.loc[
        unmatched_mask,
        ["Set", "Product Name", "Card Number", "Rarity", "Variance"],
    ].copy()

    unmatched_report["Resolved Set ID"] = pd.Series(resolved_set_ids)[unmatched_mask].values
    unmatched_report["API Card ID"] = pd.Series(api_card_ids)[unmatched_mask].values
    unmatched_report["Year"] = output.loc[unmatched_mask, "Year"].values
    unmatched_report["Image"] = output.loc[unmatched_mask, "Image"].values
    unmatched_report["Used Special Card ID"] = pd.Series(
        used_special_card_ids
    )[unmatched_mask].values

    unmatched_report["Reason"] = ""

    unmatched_report.loc[
        unmatched_report["Year"].astype(str).str.strip() == "",
        "Reason",
    ] += "missing year; "

    unmatched_report.loc[
        unmatched_report["Image"].astype(str).str.strip() == "",
        "Reason",
    ] += "missing image; "

    unmatched_report.loc[
        unmatched_report["API Card ID"].astype(str).str.startswith("mtg:")
        & (unmatched_report["Image"].astype(str).str.strip() == ""),
        "Reason",
    ] += "scryfall fetch failed; "

    unmatched_report.to_csv(UNMATCHED_CARDS_FILE, index=False)

    if failed_fetches:
        pd.DataFrame(failed_fetches).to_csv(FAILED_FETCHES_FILE, index=False)
    else:
        pd.DataFrame(
            columns=[
                "API Card ID",
                "Set",
                "Product Name",
                "Card Number",
                "Rarity",
                "Variance",
                "Candidate Card IDs",
                "Error",
            ]
        ).to_csv(FAILED_FETCHES_FILE, index=False)

    print(f"\nSaved: {OUTPUT_FILE}")
    print(f"Saved cache: {CACHE_FILE}")
    print(f"Saved unmatched report: {UNMATCHED_CARDS_FILE}")
    print(f"Saved failed fetches: {FAILED_FETCHES_FILE}")
    print(f"Total rows: {len(output)}")
    print(f"Rows with populated year: {len(output) - int(missing_year_mask.sum())}")
    print(f"Rows missing year: {int(missing_year_mask.sum())}")
    print(f"Rows with populated image URL: {len(output) - int(missing_image_mask.sum())}")
    print(f"Rows missing image URL: {int(missing_image_mask.sum())}")
    print(f"Rows using manual set ID map: {sum(used_manual_set_ids)}")
    print(f"Rows using fallback year map: {sum(used_fallback_years)}")
    print(f"Rows using special card ID map: {sum(used_special_card_ids)}")

    if not unmatched_report.empty:
        print("\nCards needing review:")
        print(
            unmatched_report[
                ["Set", "Product Name", "Card Number", "Rarity", "Variance", "Reason"]
            ].to_string(index=False)
        )

if __name__ == "__main__":
    main()
