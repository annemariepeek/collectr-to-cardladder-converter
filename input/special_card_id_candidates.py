SPECIAL_CARD_ID_CANDIDATES = {
    # Celebrations Classic Collection (these are fine, but keep fallback)
    ("cel25c", "Blastoise", "2/102"): ["cel25c-2"],
    ("cel25c", "Dark Gyarados", "8/82"): ["cel25c-8"],
    ("cel25c", "Garchomp C LV.X", "145/147"): ["cel25c-145"],
    ("cel25c", "Mewtwo EX", "54/99"): ["cel25c-54"],
    ("cel25c", "Reshiram", "113/114"): ["cel25c-113"],
    ("cel25c", "Umbreon Gold Star", "17/17"): ["cel25c-17"],
    ("cel25c", "Venusaur", "15/102"): ["cel25c-15"],

    ("g1", "Flareon EX (Full Art)", "RC28"): ["g1-rc28"],

    # These are NOT in pokemontcgsdk → leave empty so search/manual kicks in
    ("tcgclassic", "Mewtwo", "014/034"): [],
    ("tcgclassic", "Pikachu", "008/034"): [],
    ("tcgclassic", "Venusaur", "003/034"): [],

    # Neo sets (these are correct)
    ("neo4", "Dark Forretress", "35"): ["neo4-35"],
    ("neo4", "Dark Wigglytuff", "40"): ["neo4-40"],
    ("neo2", "Magnemite (26)", "26"): ["neo2-26"],
    ("neo2", "Poliwag", "62"): ["neo2-62"],
    ("neo3", "Farfetch'd", "43"): ["neo3-43"],

    # Promo edge case
    ("swshp", "Dedenne GX", "195a/214"): ["swshp-SWSH195"],

    # These sets are NOT real PokémonTCG API sets → let search handle them
    ("me2pt5", "Mega Gengar ex", "125/217"): [],
    ("me2pt5", "Mega Gengar ex", "269/217"): [],
    ("me3", "Mega Zygarde ex", "120/088"): [],
    ("me3", "Gengar", "050/088"): [],
    ("me3", "Dedenne", "093/088"): [],
    ("asc", "Mega Gengar ex", "269/217"): ["asc-269"],
    ("asc", "Mega Gengar ex", "125/217"): ["asc-125"],
    ("g1", "Flareon EX", "RC28"): ["g1-rc28"],
    ("mep", "Haunter", "027"): ["mep-27"],
    ("mep", "Mega Charizard X ex", "023"): ["mep-23"],
    ("sv2", "Mew ex", "205/165"): ["sv2-205"],
    ("sv4", "Dedenne", "093/088"): ["sv4-93"],
    ("sv4", "Gengar", "050/088"): ["sv4-50"],
    ("sv4", "Mega Zygarde ex", "120/088"): ["sv4-120"],
    ("tcgclassic", "Mewtwo", "014/034"): ["tcgclassic-14"],
    ("tcgclassic", "Pikachu", "008/034"): ["tcgclassic-8"]
}