import re


def normalize_cf_cookie(raw):
    raw = raw.strip().strip('"').strip("'")
    match = re.search(r"CF_Authorization=([^;\n]+)", raw)
    return f"CF_Authorization={match.group(1)}" if match else (
        f"CF_Authorization={raw}" if raw.startswith("eyJ") else raw
    )