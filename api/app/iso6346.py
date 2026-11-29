import re
def check_digit(prefix10: str) -> int:
    vals, v = {}, 10
    for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if v % 11 == 0: v += 1
        vals[c] = v; v += 1
    tot = 0
    for i, c in enumerate(prefix10):
        n = int(c) if c.isdigit() else vals[c]
        tot += n * (2 ** i)
    return tot % 11 % 10
def valid(num: str) -> bool:
    num = (num or "").upper().replace(" ", "")
    if not re.fullmatch(r"[A-Z]{3}[UJZ]\d{7}", num): return False
    return check_digit(num[:10]) == int(num[10])
def make(owner: str, serial: int) -> str:
    base = f"{owner}U{serial:06d}"
    return base + str(check_digit(base))
