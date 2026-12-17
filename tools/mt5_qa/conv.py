# Converts the MQL5 indicator into a C++ header (for testing it against the MQL5 API emulation in shim.h)
# and checks the source for constructs that MQL5 does not accept.
# usage: python3 conv.py <in.mq5> <out.h>
import re, sys

src, out = sys.argv[1], sys.argv[2]
raw = open(src, encoding="utf-8").read()
errors = []
if "\t" in raw:
    errors.append((0, "tab character"))
if any(ord(ch) > 126 for ch in raw):
    errors.append((0, "non-ASCII character"))

inputs = []          # (type, name)
res = [f'#line 1 "{src}"']
for i, line in enumerate(raw.split("\n"), 1):
    s = line.rstrip("\r")
    st = s.strip()
    code = re.sub(r'"(?:[^"\\]|\\.)*"', '""', st)
    code = re.sub(r"'(?:[^'\\]|\\.)*'", "''", code).split("//")[0]
    if len(s) > 140:
        errors.append((i, "line longer than 140 characters"))
    if st.startswith("#property"):
        s = ""
    elif re.match(r"^input\s+group\b", st):
        s = ""
    else:
        m = re.match(r"^input\s+(\w+)\s+(\w+)\s*=", st)
        if m:
            inputs.append((m.group(1), m.group(2)))
            s = re.sub(r"^input\s+", "", s)
        s = re.sub(r"C'(\d+),(\d+),(\d+)'", r"PK_C(\1,\2,\3)", s)
        s = re.sub(r"(const\s+)?(\w+)\s*&\s*(\w+)\s*\[\s*\]",
                   lambda mm: f"{mm.group(1) or ''}{mm.group(2)} *{mm.group(3)}", s)
    # MQL5 has no local reference variables, pointers, templates, casts operators, etc.
    if re.match(r"^(const\s+)?[A-Za-z_]\w*\s*&\s*\w+\s*=", code):
        errors.append((i, "local reference variable"))
    for pat, why in [(r"\bstatic_cast\b|\breinterpret_cast\b", "C++ cast"), (r"->", "pointer access"),
                     (r"::", "scope operator"), (r"\bauto\b", "auto"), (r"\btemplate\b", "template"),
                     (r"\bunsigned\b", "unsigned keyword"), (r"\bnullptr\b", "nullptr"),
                     (r"\b\d+(?:[uU]|[lL]{1,2}|[uU][lL]{1,2})\b", "integer literal suffix"),
                     (r"\bnew\b|\bdelete\b", "new/delete"), (r"\bstd\b", "std"), (r"\bsizeof\b", "sizeof"),
                     (r"\bnamespace\b|\busing\b", "namespace"), (r"\bthrow\b|\btry\b|\bcatch\b", "exceptions"),
                     (r'""\s*\+\s*""', "two string literals added")]:
        if re.search(pat, code):
            errors.append((i, why))
    res.append(s)

# inputs are read-only in MQL5
names = [n for _, n in inputs]
body = "\n".join(res)
for n in names:
    for m in re.finditer(r"\b" + n + r"\b\s*(=(?!=)|\+=|-=|\*=|/=|\+\+|--)", body):
        line_no = body[:m.start()].count("\n")
        if not re.match(r"^\s*\w+\s+" + n + r"\s*=", res[line_no]):
            errors.append((line_no, f"assignment to input {n}"))

setter = ["static bool PK_SetInput(const std::string& n, const std::string& v) {"]
for t, n in inputs:
    if t == "bool":
        conv = '(v == "1" || v == "true")'
    elif t == "int":
        conv = "std::stoi(v)"
    elif t == "double":
        conv = "std::stod(v)"
    elif t == "string":
        conv = "string(v)"
    elif t == "color":
        conv = "(color)std::stoul(v)"
    else:
        conv = f"({t})std::stoi(v)"
    setter.append(f'  if (n == "{n}") {{ {n} = {conv}; return true; }}')
setter.append("  return false;\n}")
open(out, "w").write(body + "\n#line 1 \"generated\"\n" + "\n".join(setter) + "\n")
for ln, why in errors:
    print(f"MQL5 CHECK: {src}:{ln}: {why}")
print(f"converted {len(res) - 1} lines, {len(inputs)} inputs, {len(errors)} problems")
sys.exit(1 if errors else 0)
