import re

def validate_sql(query, schema):

    print("SQL RECEIVED:", query)
    print("SCHEMA TABLES:", list(schema.keys()))

    query_clean = query.strip()
    query_lower = query_clean.lower()

    # ---------------- BASIC SECURITY ----------------

    if not query_lower.startswith("select"):
        raise ValueError("Only SELECT queries are allowed")

    if ";" in query_clean[:-1]:
        raise ValueError("Multiple SQL statements are not allowed")

    forbidden = [
        "insert", "update", "delete", "drop",
        "alter", "truncate", "create", "exec"
    ]

    for word in forbidden:
        if re.search(rf"\b{word}\b", query_lower):
            raise ValueError(f"Forbidden keyword: {word}")

    # ---------------- COMPLEXITY CONTROL ----------------

    if query_lower.count("select") > 4:
        raise ValueError("Query too complex")

    if len(query_clean) > 1000:
        raise ValueError("Query too long — simplify the request")

    # ---------------- TABLE VALIDATION ----------------

    tables = re.findall(r'\bfrom\s+(\w+)|\bjoin\s+(\w+)', query_lower)

    used_tables = set()
    for t in tables:
        for name in t:
            if name:
                used_tables.add(name.strip())

    schema_tables = {t.lower(): t for t in schema.keys()}

    print("USED TABLES:", used_tables)
    print("SCHEMA TABLES:", schema_tables.keys())

    for table in used_tables:
        if table not in schema_tables:
            raise ValueError(f"Invalid table used: {table}")

    # ---------------- COLUMN VALIDATION (SIMPLIFIED & SAFE) ----------------

    # Extract SELECT part
    select_match = re.search(
        r"select\s+(.*?)\s+from",
        query_clean,
        re.IGNORECASE | re.DOTALL
    )

    if not select_match:
        raise ValueError("Invalid SELECT format")

    columns_part = select_match.group(1)

    # Remove TOP, DISTINCT
    columns_part = re.sub(r"\btop\s+\d+\b", "", columns_part, flags=re.IGNORECASE)
    columns_part = re.sub(r"\bdistinct\b", "", columns_part, flags=re.IGNORECASE)

    # Remove functions like COUNT(), SUM()
    columns_part = re.sub(r"\b\w+\((.*?)\)", r"\1", columns_part)

    # Remove aliases
    columns_part = re.sub(r"\s+as\s+\w+", "", columns_part, flags=re.IGNORECASE)

    # SELECT * case
    if columns_part.strip() == "*":
        return True

    columns = [col.strip() for col in columns_part.split(",") if col.strip()]

    # Collect valid columns from schema
    valid_columns = set()
    for table in used_tables:
        actual_table = schema_tables[table]
        valid_columns.update([c.lower() for c in schema[actual_table]])

    # Validate columns (light validation, not over-strict)
    for col in columns:
        if "." in col:
            col = col.split(".")[1]

        col = col.lower()

        if col and col not in valid_columns:
            raise ValueError(f"Invalid column used: {col}")

    return True