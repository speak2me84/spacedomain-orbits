"""
T-1042: the lookup tables of the real-data builder (our own text, our own groupings).

  OWNERS          CelesTrak SATCAT OWNER code -> the name the game shows ("Russia", "United States", "ESA" ...).
                  CIS (the code for the Soviet Union and, since 1992, Russia) is shown as "USSR" for objects launched
                  before 1992 and "Russia" after (owner_name()).
  OPERATORS       conservative name patterns -> an operator / constellation tag ("SpaceX Starlink", "GPS" ...), the
                  game type for objects that have no hand-written type, and the sampling family (a cap per family keeps
                  one constellation from filling the file).  First match wins; a pattern is a plain name PREFIX
                  (upper case) unless it starts with '*' (then: anywhere in the name).
  GENERIC_DESC    our own one-line descriptions by operator tag, else by type (objects without hand-written text).
"""

OWNERS = {
    "US": "United States", "CIS": "Russia", "PRC": "China", "JPN": "Japan", "IND": "India", "UK": "United Kingdom",
    "FR": "France", "GER": "Germany", "IT": "Italy", "SPN": "Spain", "ESA": "ESA (Europe)", "ESRO": "ESRO (Europe)",
    "EUME": "EUMETSAT (Europe)", "EUTE": "Eutelsat (Europe)", "ITSO": "Intelsat", "SES": "SES (Luxembourg)",
    "O3B": "SES O3b", "GLOB": "Globalstar (US)", "ORB": "Orbcomm (US)", "IRID": "Iridium (US)", "ISS": "ISS partners",
    "CA": "Canada", "AUS": "Australia", "NZ": "New Zealand", "BRAZ": "Brazil", "ARGN": "Argentina", "MEX": "Mexico",
    "CHLE": "Chile", "PER": "Peru", "BOL": "Bolivia", "VENZ": "Venezuela", "ECU": "Ecuador", "COL": "Colombia",
    "URY": "Uruguay", "PRY": "Paraguay", "SKOR": "South Korea", "NKOR": "North Korea", "ROC": "Taiwan",
    "TWN": "Taiwan", "SING": "Singapore", "STCT": "Singapore / Taiwan", "THAI": "Thailand", "INDO": "Indonesia",
    "MALA": "Malaysia", "VTNM": "Vietnam", "PHIL": "Philippines", "BGD": "Bangladesh", "PAKI": "Pakistan",
    "LKA": "Sri Lanka", "NPL": "Nepal", "KAZ": "Kazakhstan", "UKR": "Ukraine", "BELA": "Belarus", "AZER": "Azerbaijan",
    "TMMC": "Turkmenistan", "UZB": "Uzbekistan", "TURK": "Turkey", "ISRA": "Israel", "IRAN": "Iran", "IRAQ": "Iraq",
    "SAUD": "Saudi Arabia", "UAE": "United Arab Emirates", "QAT": "Qatar", "BHR": "Bahrain", "KWT": "Kuwait",
    "JOR": "Jordan", "OMAN": "Oman", "EGYP": "Egypt", "ALG": "Algeria", "MA": "Morocco", "TUN": "Tunisia",
    "NIG": "Nigeria", "GHA": "Ghana", "KEN": "Kenya", "ETH": "Ethiopia", "RWA": "Rwanda", "UGA": "Uganda",
    "SAFR": "South Africa", "ANG": "Angola", "SEN": "Senegal", "ZWE": "Zimbabwe", "SDN": "Sudan", "MUS": "Mauritius",
    "NETH": "Netherlands", "BEL": "Belgium", "LUXE": "Luxembourg", "DEN": "Denmark", "NOR": "Norway", "SWED": "Sweden",
    "FIN": "Finland", "EST": "Estonia", "LTU": "Lithuania", "LATV": "Latvia", "POL": "Poland", "CZE": "Czechia",
    "CZCH": "Czechoslovakia", "SVK": "Slovakia", "HUN": "Hungary", "AUT": "Austria", "ASRA": "Austria",
    "SWTZ": "Switzerland", "POR": "Portugal", "GREC": "Greece", "IRL": "Ireland", "ROM": "Romania", "BUL": "Bulgaria",
    "SVN": "Slovenia", "HRV": "Croatia", "SRB": "Serbia", "MNG": "Mongolia", "BTN": "Bhutan", "KGZ": "Kyrgyzstan",
    "AB": "Arabsat", "RASC": "RascomStar-QAF", "NATO": "NATO", "IM": "Inmarsat", "AC": "AsiaSat", "ASIA": "AsiaSat",
    "CHBZ": "China / Brazil", "FRIT": "France / Italy", "GRSA": "Greece / Saudi Arabia", "USBZ": "US / Brazil",
    "NICO": "Nicaragua", "LAOS": "Laos", "CRI": "Costa Rica", "GUAT": "Guatemala", "DJI": "Djibouti",
    "TBD": "Unknown", "UNK": "Unknown",
}
CIS_BEFORE_1992 = "USSR"


def owner_name(code, launch_year=0):
    code = (code or "").strip()
    if code == "CIS" and 0 < launch_year < 1992:
        return CIS_BEFORE_1992
    return OWNERS.get(code, code or "Unknown")


# (pattern, operator tag, type when not hand-written, sampling family or None)
OPERATORS = [
    ("STARLINK", "SpaceX Starlink", "comms", "starlink"),
    ("FALCON 9", "SpaceX", "rocketbody", None),
    ("FALCON HEAVY", "SpaceX", "rocketbody", None),
    ("DREAM CHASER", "Sierra Space Dream Chaser", "station", None),     # T-1094 watchlist: the first flight (SSC Demo-1) has not launched yet
    ("*DREAM CHASER", "Sierra Space Dream Chaser", "station", None),
    ("TENACITY", "Sierra Space Dream Chaser", "station", None),
    ("SSC DEMO", "Sierra Space Dream Chaser", "station", None),
    ("SHOOTING STAR", "Sierra Space Dream Chaser", "station", None),
    ("STARLINER", "Boeing Starliner", "station", None),
    ("*STARLINER", "Boeing Starliner", "station", None),
    ("CST-100", "Boeing Starliner", "station", None),
    ("DRAGON", "SpaceX Dragon", "station", None),
    ("CREW DRAGON", "SpaceX Dragon", "station", None),
    ("STARSHIP", "SpaceX", "satellite", None),
    ("SPACEBEE", "SpaceX Swarm", "comms", "swarm"),
    ("SWARM ", "ESA", "satellite", None),      # ESA's Swarm A / B / C science satellites, not the SpaceBEE constellation
    ("TRANSPORTER", "SpaceX", "satellite", None),
    ("ONEWEB", "Eutelsat OneWeb", "comms", "oneweb"),
    ("KUIPER", "Amazon Kuiper", "comms", "kuiper"),
    ("QIANFAN", "Qianfan", "comms", "qianfan"),
    ("G60", "Qianfan", "comms", "qianfan"),
    ("GUOWANG", "Guowang", "comms", "guowang"),
    ("HULIANWANG", "Guowang", "comms", "guowang"),
    ("SATNET", "Guowang", "comms", "guowang"),
    ("IRIDIUM", "Iridium", "comms", "iridium"),
    ("GLOBALSTAR", "Globalstar", "comms", "globalstar"),
    ("ORBCOMM", "Orbcomm", "comms", "orbcomm"),
    ("O3B", "SES O3b", "comms", None),
    ("SES", "SES", "comms", None),
    ("ASTRA", "SES", "comms", None),
    ("INTELSAT", "Intelsat", "comms", None),
    ("IS-", "Intelsat", "comms", None),
    ("EUTELSAT", "Eutelsat", "comms", None),
    ("INMARSAT", "Inmarsat", "comms", None),
    ("VIASAT", "Viasat", "comms", None),
    ("TELESAT", "Telesat", "comms", None),
    ("LIGHTSPEED", "Telesat", "comms", None),
    ("SPACEMOBILE", "AST SpaceMobile", "comms", None),
    ("BLUEBIRD", "AST SpaceMobile", "comms", None),
    ("E-SPACE", "E-Space", "comms", "espace"),
    ("TDRS", "NASA TDRS", "comms", None),
    ("YAMAL", "Gazprom Yamal", "comms", None),
    ("EXPRESS", "RSCC Express", "comms", None),
    ("LUCH", "Luch", "comms", None),
    ("GONETS", "Gonets", "comms", "gonets"),
    ("MOLNIYA", "Molniya", "comms", None),
    ("MERIDIAN", "Meridian", "comms", None),
    ("NAVSTAR", "GPS", "navigation", None),
    ("GPS", "GPS", "navigation", None),
    ("GSAT0", "Galileo", "navigation", None),
    ("GALILEO", "Galileo", "navigation", None),
    ("BEIDOU", "BeiDou", "navigation", None),
    ("QZS", "QZSS", "navigation", None),
    ("MICHIBIKI", "QZSS", "navigation", None),
    ("IRNSS", "NavIC", "navigation", None),
    ("NVS", "NavIC", "navigation", None),
    ("GLONASS", "GLONASS", "navigation", None),
    ("ISS OBJECT", "ISS", "satellite", None),      # small craft set loose from the ISS, not yet named
    ("ISS (", "ISS", "station", None),
    ("ISS", "ISS", "station", None),
    ("CSS (", "Tiangong", "station", None),
    ("TIANHE", "Tiangong", "station", None),
    ("WENTIAN", "Tiangong", "station", None),
    ("MENGTIAN", "Tiangong", "station", None),
    ("SHENZHOU", "Tiangong", "station", None),
    ("TIANZHOU", "Tiangong", "station", None),
    ("SOYUZ", "Roscosmos Soyuz", "station", None),
    ("PROGRESS", "Roscosmos Progress", "station", None),
    ("CYGNUS", "Northrop Grumman Cygnus", "station", None),
    ("HTV", "JAXA HTV", "station", None),
    ("NOAA", "NOAA", "weather", None),
    ("GOES", "NOAA", "weather", None),
    ("METEOSAT", "EUMETSAT", "weather", None),
    ("METOP", "EUMETSAT", "weather", None),
    ("HIMAWARI", "JMA Himawari", "weather", None),
    ("FENGYUN", "CMA Fengyun", "weather", None),
    ("METEOR", "Roshydromet Meteor", "weather", None),
    ("ELEKTRO", "Roshydromet Elektro", "weather", None),
    ("SENTINEL", "Copernicus", "earthobs", None),
    ("LANDSAT", "Landsat", "earthobs", None),
    ("FLOCK", "Planet", "earthobs", "planet"),
    ("SKYSAT", "Planet", "earthobs", "planet"),
    ("PELICAN", "Planet", "earthobs", "planet"),
    ("LEMUR", "Spire", "earthobs", "spire"),
    ("ICEYE", "ICEYE", "earthobs", "iceye"),
    ("CAPELLA", "Capella", "earthobs", None),
    ("WORLDVIEW", "Maxar WorldView", "earthobs", None),
    ("JILIN", "Chang Guang Jilin", "earthobs", "jilin"),
    ("YAOGAN", "Yaogan", "earthobs", "yaogan"),
    ("GAOFEN", "Gaofen", "earthobs", None),
    ("HAWK", "HawkEye 360", "earthobs", None),
    ("*R/B", "", "rocketbody", None),
    ("*DEB", "", "debris", None),
]

GENERIC_DESC_BY_OP = {
    "SpaceX Starlink": "One of thousands of SpaceX broadband satellites in low orbit, relaying internet to dishes on the ground.",
    "Eutelsat OneWeb": "A OneWeb broadband satellite in a high, near-polar low orbit, one of several hundred.",
    "Amazon Kuiper": "An Amazon Kuiper broadband satellite, part of a constellation still being launched.",
    "Qianfan": "A Qianfan broadband satellite, part of a large Chinese constellation in low orbit.",
    "Guowang": "A Guowang broadband satellite, part of China's national low-orbit network.",
    "Iridium": "An Iridium phone and data relay; the constellation covers the whole globe, poles included.",
    "Globalstar": "A Globalstar satellite relaying satellite-phone calls and messages.",
    "Orbcomm": "An Orbcomm satellite relaying short messages from trucks, ships and machines.",
    "GPS": "A GPS satellite of the United States. Its timing signals let receivers work out where they are.",
    "Galileo": "A satellite of Galileo, the European navigation system.",
    "GLONASS": "A satellite of GLONASS, Russia's navigation system.",
    "BeiDou": "A satellite of BeiDou, China's navigation system.",
    "QZSS": "A satellite of Japan's regional navigation system, often high over Japan and Australia.",
    "NavIC": "A satellite of NavIC, India's regional navigation system.",
    "Planet": "A small imaging satellite that photographs the whole land surface again and again.",
    "Spire": "A shoebox-sized satellite that tracks ships and planes and senses the weather.",
    "Yaogan": "A Chinese remote-sensing satellite; most fly in small groups.",
    "SpaceX Dragon": "A SpaceX Dragon capsule carrying crew or cargo to a station.",
    "Sierra Space Dream Chaser": "A Dream Chaser cargo spaceplane or its cargo module: a winged lifting body that lands on a runway.",
    "Boeing Starliner": "A Boeing Starliner capsule visiting a space station.",
    "Northrop Grumman Cygnus": "A Cygnus cargo ship bringing supplies to the space station.",
    "Roscosmos Soyuz": "A Soyuz crew ship docked at or flying to the space station.",
    "Roscosmos Progress": "A Progress cargo ship docked at or flying to the space station.",
    "SpaceX": "Hardware launched by SpaceX.",
    "Tiangong": "Part of China's Tiangong station traffic: a module or a visiting ship.",
    "ISS": "Part of the International Space Station traffic.",
    "NOAA": "A United States weather satellite run by NOAA.",
    "EUMETSAT": "A European weather satellite run by EUMETSAT.",
    "Copernicus": "A Sentinel satellite of the European Copernicus programme, watching land, sea and air.",
}

TYPES_V2 = {
    "station": {"label": "Space station or crew ship", "desc": "A crewed station, a module of one, or a ship that visits one."},
    "telescope": {"label": "Space telescope", "desc": "An observatory above the air, which blurs and blocks much of the sky's light."},
    "science": {"label": "Science satellite", "desc": "Studies the Earth, the Sun or the wider universe from orbit."},
    "weather": {"label": "Weather satellite", "desc": "Watches clouds, storms and temperatures to help forecasters."},
    "navigation": {"label": "Navigation satellite", "desc": "Sends timing signals that receivers on the ground use to find their position."},
    "comms": {"label": "Communications satellite", "desc": "Relays internet, television, phone or data traffic."},
    "earthobs": {"label": "Earth observation", "desc": "Photographs or scans the ground, the oceans and the ice."},
    "rocketbody": {"label": "Rocket body", "desc": "A spent upper stage left in orbit after a launch. It tumbles and catches sunlight."},
    "debris": {"label": "Debris", "desc": "A fragment from a break-up, a collision or a test. Nobody can steer it."},
    "satellite": {"label": "Satellite", "desc": "A working satellite in Earth orbit."},
}


def classify(name, satcat_type="", group="", owner=""):
    """(operator tag, type, family) for an object without a hand-written entry. Conservative: unknown names get ("", default, None)."""
    up = (name or "").upper().strip()
    for pat, op, typ, fam in OPERATORS:
        if pat.startswith("*"):
            if pat[1:] in up:
                return op, typ, fam
        elif up.startswith(pat):
            return op, typ, fam
    if owner == "ISS" and group == "stations":
        return "ISS", "station", None      # an ISS module catalogued on its own (POISK, ...)
    if group in ("gps-ops",):
        return "GPS", "navigation", None
    if group in ("glo-ops",):
        return "GLONASS", "navigation", None
    if group in ("galileo",):
        return "Galileo", "navigation", None
    if group in ("beidou",):
        return "BeiDou", "navigation", None
    if group == "weather":
        return "", "weather", None
    if group == "science":
        return "", "science", None
    # (the "stations" group also lists the small cubesats set loose from the stations: they stay plain satellites)
    st = (satcat_type or "").upper()
    if st == "R/B":
        return "", "rocketbody", None
    if st == "DEB":
        return "", "debris", None
    return "", "satellite", None


def generic_desc(op, typ):
    if op in GENERIC_DESC_BY_OP:
        return GENERIC_DESC_BY_OP[op]
    return ""      # empty: the app shows the type's description


# T-1094 (D-1094): visiting vehicles (crew / cargo ships and spaceplanes). An object whose name matches gets flags bit 2 in orbits_v2.bin; the
# app gives it our own replica by the same name patterns (unity Resources/RealData/blueprints.json, family "vehicle"). Prefix match unless the
# pattern starts with '*' (anywhere). Rocket bodies and debris of their launches never count.
VISITING = ["DREAM CHASER", "*DREAM CHASER", "TENACITY", "SSC DEMO", "SHOOTING STAR", "STARLINER", "*STARLINER", "CST-100", "DRAGON", "CREW DRAGON",
            "CYGNUS", "SOYUZ", "PROGRESS", "HTV", "SHENZHOU", "TIANZHOU"]

# flags bits of orbits_v2.bin (u8)
FLAG_CURATED = 1       # one of the ~300 hand-picked objects
FLAG_NEW = 2           # in CelesTrak's last-30-days group at build time (a new launch)
FLAG_VISITING = 4      # a visiting vehicle (VISITING)
FLAGS_KNOWN = FLAG_CURATED | FLAG_NEW | FLAG_VISITING


def is_visiting(name):
    up = (name or "").upper().strip()
    if "R/B" in up or " DEB" in up or up.endswith("DEB"):
        return False
    for pat in VISITING:
        if pat.startswith("*"):
            if pat[1:] in up:
                return True
        elif up.startswith(pat):
            return True
    return False
