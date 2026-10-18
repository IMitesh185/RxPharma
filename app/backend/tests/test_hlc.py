from rxpharma.kernel.clock import Clock


def test_hlc_strictly_monotonic():
    c = Clock()
    prev = c.hlc()
    for _ in range(2000):
        cur = c.hlc()
        assert cur > prev, "HLC must be strictly increasing (sortable order)"
        prev = cur
