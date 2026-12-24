def unique(items):
    return [item for i, item in enumerate(items) if i == 0 or item != items[i - 1]]
