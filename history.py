"""What really happened, as inputs for a town in the "history" world, and the records to check it against.

England, or England and Wales. Sources and judgement calls are in HISTORY.md. None of this is ever shown to Atheon.
Year N of a run is 1826 + N.
"""
from town import START, WORKS

# When each thing became ordinary in an English town, not when it was invented.
ARRIVES = {"crop rotation": 1826, "iron plough": 1826, "printing press": 1826, "steam engine": 1826,
           "railway": 1850, "telegraph": 1852, "vaccination": 1853, "anaesthetic": 1853, "chemical fertiliser": 1855,
           "covered drains": 1875, "filtered piped water": 1875, "germ theory": 1884, "antitoxins": 1895,
           "clean-handed midwifery": 1903, "electric light": 1930, "penicillin": 1945}
SPREAD = 10  # years for the know-how behind a new thing to become common

# (cause, name, deaths per 1,000 people that year, what protects against it)
SHOCKS = {1832: [("epidemic", "cholera", 2.3, "clean")], 1849: [("epidemic", "cholera", 3.0, "clean")], 1854: [("epidemic", "cholera", 1.1, "clean")],
          1866: [("epidemic", "cholera", 1.0, "clean")], 1871: [("epidemic", "smallpox", 1.0, "vaccine")], 1872: [("epidemic", "smallpox", .8, "vaccine")],
          1914: [("violence", "war", 1.5, None)], 1915: [("violence", "war", 4.5, None)], 1916: [("violence", "war", 4.5, None)],
          1917: [("violence", "war", 4.5, None)], 1918: [("violence", "war", 4.5, None), ("epidemic", "influenza", 2.7, None)], 1919: [("epidemic", "influenza", 1.0, None)]}
BAD_HARVESTS = (1875, 1877, 1878, 1879)
IMPORTED = [(1835, .02), (1865, .24), (1885, .45), (1914, .80)]  # share of grain from abroad

# Registrar General, England and Wales, per 1,000 a year; 1821 and 1841 from Wrigley et al., England.
DEATHS = {(1841, 1845): 21.4, (1846, 1850): 23.3, (1851, 1855): 22.7, (1856, 1860): 21.8, (1861, 1865): 22.6, (1866, 1870): 22.4, (1871, 1875): 22.0,
          (1876, 1880): 20.8, (1881, 1885): 19.4, (1886, 1890): 18.9, (1891, 1895): 18.7, (1896, 1900): 17.7, (1901, 1905): 16.0, (1906, 1910): 14.7,
          (1911, 1915): 14.3, (1916, 1920): 14.4, (1921, 1925): 12.1}
BABIES = .40  # share of sickness deaths that were babies: 148 per 1,000 births x 32.3 births per 1,000 people = 4.8 of about 12 (1841-45)
DEATHS_EARLY = [(1821, 23.7), (1841, 21.6)]
BIRTHS = [(1821, 40.2), (1841, 35.6), (1853, 33.9), (1858, 34.4), (1863, 35.1), (1868, 35.3), (1873, 35.5), (1878, 35.3), (1883, 33.5), (1888, 31.4),
          (1893, 30.5), (1898, 29.3), (1903, 28.2), (1908, 26.3), (1913, 23.9), (1918, 21.5), (1923, 19.9), (1928, 16.7)]

TREND_ENDS = 1876  # births follow the records up to here; then the town's own schooling decides
GROWING_UP, SCHOOLED, FEWER, LOWEST = 35, .39, 3.0, 14.9  # shaped on the 1878-1925 records. See births()


def births(year, parents):
    """Per 1,000 people. parents: how schooled today's parents are. Schooled parents have fewer children, whenever that happens."""
    return max(LOWEST, between(BIRTHS, min(year, TREND_ENDS)) * (1 - FEWER * max(0, parents - SCHOOLED)))


def between(points, year):
    """Straight line between known years, flat outside them."""
    if year <= points[0][0]: return points[0][1]
    for (a, x), (b, y) in zip(points, points[1:]):
        if year <= b: return x + (y - x) * (year - a) / (b - a)
    return points[-1][1]


def country(year):
    """How skilled an ordinary town is by now: using a thing teaches the know-how it needs."""
    out = dict(START)
    for work, arrived in ARRIVES.items():
        share = 1 if arrived <= 1826 else max(0, min(1, (year - arrived + 1) / SPREAD))
        for skill, need in WORKS[work][0].items():
            out[skill] = max(out[skill], START[skill] + share * (need - START[skill]))
    return out
