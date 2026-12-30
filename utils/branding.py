APP_BRAND = "Bizflow"

_LEGACY_APP_BRANDS = {
    "foodiepos",
    "foodie pos",
    "snack city",
    "snack city pos",
    "uh billing system",
}


def restaurant_display_name(value) -> str:
    name = str(value or "").strip()
    if not name or name.casefold() in _LEGACY_APP_BRANDS:
        return APP_BRAND
    return name
