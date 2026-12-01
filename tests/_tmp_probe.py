import json

content = '{"a": 1,\n    "b": 2,'
print("content len:", len(content))
print("content repr:", repr(content))

# Original strategy 2 (largest first), seal with "\n"
print("\n--- Original strategy 2 (largest first, seal with \\\\n) ---")
for i in range(len(content), 0, -1):
    candidate = content[:i].strip()
    if not candidate.endswith("}"):
        candidate += "\n"
    try:
        json.loads(candidate)
        print(f"i={i}: VALID -> {candidate!r}")
    except json.JSONDecodeError:
        print(f"i={i}: INVALID")

# Strategy 2 with "seal with }", largest first
print("\n--- Seal with } largest first ---")
for i in range(len(content), 0, -1):
    candidate = content[:i].strip()
    if not candidate.endswith("}"):
        candidate += "}"
    try:
        json.loads(candidate)
        print(f"i={i}: VALID -> {candidate!r} -> {json.loads(candidate)!r}")
    except json.JSONDecodeError:
        print(f"i={i}: INVALID")

# Strategy 2 with "seal with }", smallest first
print("\n--- Seal with } smallest first ---")
for i in range(0, len(content) + 1):
    candidate = content[:i].strip()
    if not candidate.endswith("}"):
        candidate += "}"
    try:
        json.loads(candidate)
        print(f"i={i}: VALID -> {candidate!r} -> {json.loads(candidate)!r}")
    except json.JSONDecodeError:
        print(f"i={i}: INVALID")
