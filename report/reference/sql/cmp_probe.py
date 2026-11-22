import math
def norm_cell(v, casefold=False):
    if v is None: return (0, None)
    if isinstance(v, (bool, int, float)): return (1, float(v))
    if isinstance(v, bytes): return (3, v.hex())
    s = str(v).strip()
    return (2, s.casefold() if casefold else s)
def cell_eq(a, b, tol=1e-6):
    if a[0] != b[0]: return False
    if a[0] == 1: return math.isclose(a[1], b[1], rel_tol=tol, abs_tol=tol)
    return a[1] == b[1]
def sort_key(row):
    return tuple((t, round(v, 4) if t == 1 else ("" if v is None else v)) for t, v in row)
def same_result(got, exp, ordered=False, tol=1e-6, casefold=False):
    g = [tuple(norm_cell(c, casefold) for c in r) for r in got]
    e = [tuple(norm_cell(c, casefold) for c in r) for r in exp]
    if len(g) != len(e) or any(len(a) != len(b) for a, b in zip(g, e)): return False
    if not ordered:
        g, e = sorted(g, key=sort_key), sorted(e, key=sort_key)
    return all(cell_eq(x, y, tol) for a, b in zip(g, e) for x, y in zip(a, b))
print("int vs float 3 == 3.0:", same_result([(3,)], [(3.0,)]))
print("multiset order-insensitive:", same_result([(1,'a'),(2,'b')], [(2,'b'),(1,'a')]))
print("ordered mismatch:", same_result([(1,'a'),(2,'b')], [(2,'b'),(1,'a')], ordered=True))
print("duplicates matter:", same_result([(1,),(1,)], [(1,)]))
print("NULL == NULL:", same_result([(None, 1)], [(None, 1)]))
print("NULL vs 0:", same_result([(None,)], [(0,)]))
print("float tol:", same_result([(0.1+0.2,)], [(0.3,)]))
print("'1' vs 1 (type differs):", same_result([('1',)], [(1,)]))
print("trailing space:", same_result([('CH ',)], [('CH',)]))
