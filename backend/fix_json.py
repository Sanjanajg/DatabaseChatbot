# fix_json.py

with open("data.json", "r", encoding="utf-8") as f:
    content = f.read()

# remove BOM if present
content = content.lstrip('\ufeff')

with open("data_fixed.json", "w", encoding="utf-8") as f:
    f.write(content)