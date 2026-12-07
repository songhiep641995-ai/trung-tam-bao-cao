"""So hai lượt điền. Dùng: so_sanh.py <lượt1.json> <lượt2.json>. In JSON danh sách ô lệch."""
import json
import sys


def phang(d):
    if "o" in d:
        return {k: v for k, v in d["o"].items()}
    return {f"bang{x['t']}!r{x['r']}c{x['c']}": x["v"] for x in d.get("bang", [])} | d.get("thay", {})


a = phang(json.load(open(sys.argv[1], encoding="utf-8")))
b = phang(json.load(open(sys.argv[2], encoding="utf-8")))
lech = []
for k in sorted(set(a) | set(b)):
    x, y = a.get(k), b.get(k)
    if isinstance(x, float) and isinstance(y, float) and abs(x - y) < 1e-9:
        continue
    if x != y:
        lech.append({"vi_tri": k, "luot_1": str(x), "luot_2": str(y)})
print(json.dumps(lech, ensure_ascii=False))
print(f"# {len(a)} ô lượt 1, {len(b)} ô lượt 2, {len(lech)} ô lệch", file=sys.stderr)
