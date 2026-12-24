def overlaps(a, b):
    if a[0] >= a[1] or b[0] >= b[1]:
        return False
    return max(a[0], b[0]) < min(a[1], b[1])
