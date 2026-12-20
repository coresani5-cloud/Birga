"""Qurilma nomini chiroyli qilish: Samsung model kodi (SM-A525F) -> sotuvdagi nomi (Galaxy A52)."""
import re

_SM = {"A525": "Galaxy A52", "A526": "Galaxy A52 5G", "A528": "Galaxy A52s", "A536": "Galaxy A53", "A546": "Galaxy A54", "A556": "Galaxy A55",
       "A515": "Galaxy A51", "A505": "Galaxy A50", "A325": "Galaxy A32", "A336": "Galaxy A33", "A346": "Galaxy A34", "A356": "Galaxy A35",
       "A225": "Galaxy A22", "A235": "Galaxy A23", "A245": "Galaxy A24", "A255": "Galaxy A25", "A125": "Galaxy A12", "A135": "Galaxy A13",
       "A145": "Galaxy A14", "A155": "Galaxy A15", "A057": "Galaxy A05s", "A055": "Galaxy A05", "A045": "Galaxy A04", "A035": "Galaxy A03",
       "A715": "Galaxy A71", "A725": "Galaxy A72", "A736": "Galaxy A73", "M325": "Galaxy M32", "M336": "Galaxy M33", "M346": "Galaxy M34",
       "S901": "Galaxy S22", "S906": "Galaxy S22+", "S908": "Galaxy S22 Ultra", "S911": "Galaxy S23", "S918": "Galaxy S23 Ultra",
       "S921": "Galaxy S24", "S928": "Galaxy S24 Ultra", "S711": "Galaxy S23 FE", "G991": "Galaxy S21", "G998": "Galaxy S21 Ultra",
       "G990": "Galaxy S21 FE", "N986": "Galaxy Note20 Ultra", "F936": "Galaxy Z Fold4", "F721": "Galaxy Z Flip4", "X205": "Galaxy Tab A8"}


def pretty(name: str) -> str:
    """'Samsung SM-A525F' -> 'Samsung Galaxy A52'; boshqasi o'zgarmaydi."""
    m = re.search(r"SM-([A-Z]\d{3})[A-Z0-9/]*", name or "", re.I)
    if m and m.group(1).upper() in _SM:
        return (name[:m.start()] + _SM[m.group(1).upper()] + name[m.end():]).strip()
    return name
