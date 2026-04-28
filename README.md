# Collectr to Card Ladder Converter

This project converts a Collectr CSV export into a Card Ladder-compatible CSV.

The script is designed to be reusable over time as cards are added to or removed from a collection. Most card data is fetched automatically from the Pokémon TCG API or Scryfall, while known edge cases are handled through small manual mapping files in the `input/` folder.

## Project structure

```text
.
├── main.py
├── helpers.py
├── export_dylan_collection.csv
├── card_ladder.csv
├── pokemon_card_cache.json
├── unmatched_cards.csv (generated)
├── failed_card_fetches.csv (generated)
└── input/
    ├── collectr_set_name_to_api_set_id.py
    ├── manual_card_overrides.py
    ├── mtg.py
    ├── special_card_id_candidates.py
    └── unmatched_set_name_to_year.py
```

## What each file does

### `main.py`

Runs the conversion from the Collectr export to the Card Ladder format.

It handles:

- Reading the Collectr CSV
- Resolving set names to API set IDs
- Fetching Pokémon card images from the Pokémon TCG API
- Fetching Magic: The Gathering images from Scryfall
- Applying manual overrides for cards that APIs do not support well
- Writing the final `card_ladder.csv`
- Writing review/debug files for unmatched or failed cards

### `input/collectr_set_name_to_api_set_id.py`

Maps Collectr set names to Pokémon TCG API set IDs.

Use this when Collectr uses a set name that does not exactly match the Pokémon TCG API set name.

Example:

```python
collectr_set_name_to_api_set_id = {
    "SV: 151": "sv3pt5",
    "Generations: Radiant Collection": "g1",
}
```

### `input/manual_card_overrides.py`

Hardcoded card overrides for cards that should not rely on the API.

Use this for:

- Cards missing from the Pokémon TCG API
- Promo cards with inconsistent IDs
- Metal cards or miscellaneous product cards
- Cards where you already have a known image URL
- Newer sets not yet supported by the SDK/API

Example:

```python
MANUAL_CARD_OVERRIDES = {
    ("Mega Evolution Promos", "Haunter", "027"): {
        "id": "mep-27",
        "year": 2025,
        "image_url": "https://tcgplayer-cdn.tcgplayer.com/product/659232_in_1000x1000.jpg",
    },
}
```

The key format is:

```python
(set_id_or_collectr_set_name, product_name, card_number)
```

The project supports both API set IDs and raw Collectr set names as keys.

### `input/special_card_id_candidates.py`

Candidate card IDs to try before falling back to search.

Use this when the card exists in the Pokémon TCG API, but the default generated ID is wrong.

Example:

```python
SPECIAL_CARD_ID_CANDIDATES = {
    ("cel25c", "Blastoise", "2/102"): ["cel25c-2"],
}
```

### `input/unmatched_set_name_to_year.py`

Fallback years for sets that may not resolve through the API.

Use this when the output CSV has a missing year but the card image is otherwise fine.

Example:

```python
unmatched_set_name_to_year = {
    "Mega Evolution Promos": "2025",
}
```

### `input/mtg.py`

Contains MTG/Scryfall-specific set mappings.

Use this for non-Pokémon cards that should be fetched through Scryfall instead of the Pokémon TCG API.

## How to run

1. Export your collection from Collectr as a CSV.

2. Put the CSV in the project root.

3. Make sure the filename matches the value in `main.py`:

```python
INPUT_FILE = "export_dylan_collection.csv"
```

4. Optional: set a Pokémon TCG API key.

```bash
export POKEMONTCG_API_KEY="your_api_key_here"
```

5. Run the script.

```bash
python main.py '{desired psa grade of card}'
```

6. Review the generated files.

```text
card_ladder.csv           Final Card Ladder import file
pokemon_card_cache.json   Cached API/manual results
unmatched_cards.csv       Cards still missing year/image data
failed_card_fetches.csv   API fetch errors and candidates tried
```

## Normal workflow when updating the collection

When new cards are added or removed from the Collectr CSV:

1. Replace `export_dylan_collection.csv` with the new Collectr export.

2. Run:

```bash
python main.py
```

3. Open `unmatched_cards.csv`.

4. If `unmatched_cards.csv` is empty, the conversion is done.

5. If cards appear in `unmatched_cards.csv`, follow the troubleshooting steps below.

## How to fix a card that cannot be found

Start with `unmatched_cards.csv`. Each row tells you what is missing.

Common reasons:

- `missing image`
- `missing year`
- `missing year; missing image`
- `scryfall fetch failed`

### Step 1: Check the resolved set ID

Look at these columns in `unmatched_cards.csv`:

```text
Set
Product Name
Card Number
Resolved Set ID
API Card ID
Reason
```

If `Resolved Set ID` is blank or wrong, update:

```text
input/collectr_set_name_to_api_set_id.py
```

Example:

```python
collectr_set_name_to_api_set_id = {
    "Mega Evolution Promos": "mep",
}
```

Then rerun:

```bash
python main.py
```

### Step 2: Check if only the year is missing

If the card has an image but the year is missing, add the set year to:

```text
input/unmatched_set_name_to_year.py
```

Example:

```python
unmatched_set_name_to_year = {
    "Miscellaneous Cards & Products": "2023",
}
```

Then rerun:

```bash
python main.py
```

### Step 3: Check if the generated card ID is wrong

If the set ID is correct but the card image is still missing, check `failed_card_fetches.csv`.

Look at:

```text
API Card ID
Candidate Card IDs
Error
```

If the API card exists but the generated ID is wrong, add a candidate to:

```text
input/special_card_id_candidates.py
```

Example:

```python
SPECIAL_CARD_ID_CANDIDATES = {
    ("g1", "Flareon EX (Full Art)", "RC28"): ["g1-rc28"],
}
```

Then rerun:

```bash
python main.py
```

### Step 4: Use a manual override if the API does not support the card

Use `manual_card_overrides.py` when:

- The card does not exist in the Pokémon TCG API
- The SDK returns `no results`
- The SDK returns `MissingValueError`
- The card is a promo, metal card, miscellaneous product, or newer unreleased/recent set
- You want to force a specific image URL

Add an entry like this:

```python
MANUAL_CARD_OVERRIDES = {
    ("Mega Evolution Promos", "Haunter", "027"): {
        "id": "mep-27",
        "year": 2025,
        "image_url": "https://tcgplayer-cdn.tcgplayer.com/product/659232_in_1000x1000.jpg",
    },
}
```

Then rerun:

```bash
python main.py
```

### Step 5: Use raw Collectr set names when set resolution is unreliable

Manual overrides can use either the resolved API set ID or the raw Collectr set name.

If this does not work:

```python
("mep", "Haunter", "027")
```

Use this instead:

```python
("Mega Evolution Promos", "Haunter", "027")
```

This is useful when `Resolved Set ID` is blank in `unmatched_cards.csv`.

### Step 6: Clear stale cache entries if needed

The script uses `pokemon_card_cache.json`.

If a card was previously cached with a failed result, the script should retry it if the image is blank or there is an error. If something still looks stale, delete the specific card entry from the cache or delete the whole cache file:

```bash
rm pokemon_card_cache.json
python main.py
```

## Decision guide

Use this quick guide when fixing unmatched cards:

| Problem | File to update |
|---|---|
| Set name does not resolve | `collectr_set_name_to_api_set_id.py` |
| Year is missing | `unmatched_set_name_to_year.py` |
| API card ID is slightly wrong | `special_card_id_candidates.py` |
| Card is not supported by the API | `manual_card_overrides.py` |
| Card is MTG / Final Fantasy | `mtg.py` |
| Cached bad data keeps appearing | `pokemon_card_cache.json` |

## Notes on card IDs

Most Pokémon card IDs follow this format:

```text
{set_id}-{card_number}
```

Examples:

```text
sv3pt5-205
cel25c-2
g1-rc28
```

Rules:

- Drop leading zeroes for numeric card numbers.
  - `027` becomes `27`
  - `050/088` becomes `50`
- Keep special prefixes like `RC`.
  - `RC28` becomes `rc28`
- Use only the number before the slash.
  - `205/165` becomes `205`

## Recommended review process

After every run:

1. Open `card_ladder.csv`.
2. Confirm rows have the expected image URLs.
3. Open `unmatched_cards.csv`.
4. Fix any remaining rows using the steps above.
5. Rerun the script until `unmatched_cards.csv` is empty or only contains cards you intentionally want to review manually.

## Future maintenance tips

- Prefer `manual_card_overrides.py` for known edge cases.
- Prefer `special_card_id_candidates.py` only when the card exists in the API.
- Keep image URLs stable where possible.
- Add comments above unusual overrides explaining why they are manual.
- Do not remove old overrides unless you are sure those cards are no longer needed.
- When removing cards from the Collectr CSV, no code changes should be required.
