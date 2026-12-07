"""UK balance-sheet quartiles from CFO Pal (https://www.cfopal.co.uk/benchmarks),
computed from Companies House filed accounts, 2026-Q4. Contains public sector
information licensed under the Open Government Licence v3.0.

Sized by employee count, not revenue. The source holds no trading figures.
Each row: (lower quartile, median, upper quartile, companies)."""

BASE_URL = "https://www.cfopal.co.uk/benchmarks/"
BANDS = ("10 to 49 employees", "50 or more employees")
FIGURES = (("current", "Current ratio"), ("cash", "Cash at bank"),
           ("creditors", "Creditors due within one year"), ("net_assets", "Net assets"))


def _sector(name, slug, small, large):
    return {"name": name, "url": BASE_URL + slug, "bands": dict(zip(BANDS, (small, large)))}


def _band(current, cash, creditors, net_assets):
    return {"current": current, "cash": cash, "creditors": creditors, "net_assets": net_assets}


INFO_COMMS = _sector(
    "Information and communication", "information-communication",
    _band((1.03, 1.64, 2.88, 1138), (99799, 286149, 744393, 1834),
          (211307, 518780, 1336774, 1165), (49361, 331561, 976207, 1751)),
    _band((1.00, 1.56, 2.83, 207), (333205, 1110090, 3168360, 278),
          (1134173, 4029248, 7055879, 215), (260477, 1883583, 5558036, 257)),
)
PROFESSIONAL = _sector(
    "Professional, scientific and technical", "professional-scientific-technical",
    _band((1.18, 1.85, 3.19, 1710), (76880, 236633, 576280, 2818),
          (177986, 351384, 773300, 1743), (106131, 375296, 902722, 2796)),
    _band((1.15, 1.71, 2.56, 243), (108622, 549791, 1493072, 391),
          (884121, 1746489, 4198747, 257), (489104, 1532965, 3534835, 375)),
)
MANUFACTURING = _sector(
    "Manufacturing", "manufacturing",
    _band((1.17, 1.87, 3.29, 2527), (56978, 210561, 581235, 4278),
          (222125, 476910, 982416, 2545), (166878, 581920, 1526848, 4368)),
    _band((1.28, 1.89, 2.96, 612), (164981, 704733, 2115046, 921),
          (1505690, 2976440, 6863976, 621), (1514319, 3945081, 8840396, 906)),
)
RETAIL = _sector(
    "Wholesale and retail trade, motor repair", "wholesale-retail-motor",
    _band((1.07, 1.69, 2.92, 3401), (48504, 177907, 521148, 5290),
          (174705, 419142, 952843, 3434), (82175, 408152, 1342585, 5567)),
    _band((1.16, 1.64, 2.64, 429), (177036, 656316, 2117232, 678),
          (1321490, 3641699, 8517527, 439), (1137017, 3313397, 8031626, 665)),
)
HEALTH = _sector(
    "Human health and social work", "health-social-work",
    _band((0.88, 1.63, 3.45, 1612), (28557, 89720, 240318, 2110),
          (45055, 112943, 277094, 1692), (16824, 124123, 487016, 2617)),
    _band((1.02, 1.61, 2.66, 551), (83469, 237513, 549906, 859),
          (222588, 489598, 1406304, 564), (161704, 571172, 1860949, 841)),
)

BY_INDUSTRY = {
    "services": [INFO_COMMS, PROFESSIONAL],
    "saas": [INFO_COMMS],
    "manufacturing": [MANUFACTURING],
    "retail": [RETAIL],
    "healthcare": [HEALTH],
}
