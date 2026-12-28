"""Text -> only what the Ukrainian Piper voice can read: numbers, % and Latin letters become words."""
import re

ONES_M = "нуль один два три чотири п'ять шість сім вісім дев'ять десять одинадцять дванадцять тринадцять чотирнадцять п'ятнадцять шістнадцять сімнадцять вісімнадцять дев'ятнадцять".split()
TENS = "_ _ двадцять тридцять сорок п'ятдесят шістдесят сімдесят вісімдесят дев'яносто".split()
HUNDREDS = "_ сто двісті триста чотириста п'ятсот шістсот сімсот вісімсот дев'ятсот".split()
BIG = [None, ("тисяча", "тисячі", "тисяч"), ("мільйон", "мільйони", "мільйонів"), ("мільярд", "мільярди", "мільярдів")]
UNITS = {
    "%": ("відсоток", "відсотки", "відсотків", "відсотка"), "°c": ("градус", "градуси", "градусів", "градуса"),
    "°": ("градус", "градуси", "градусів", "градуса"), "гб": ("гігабайт", "гігабайти", "гігабайтів", "гігабайта"),
    "мб": ("мегабайт", "мегабайти", "мегабайтів", "мегабайта"), "тб": ("терабайт", "терабайти", "терабайтів", "терабайта"),
    "грн": ("гривня", "гривні", "гривень", "гривні"),
}
SIGNS = {"&": " і ", "+": " плюс ", "=": " дорівнює ", "@": " собака ", "#": " решітка ", "/": " ", "_": " ", "*": " "}
SPELL = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "ей бі сі ді і еф джі ейч ай джей кей ел ем ен оу пі кю ар ес ті ю ві даблю ікс вай зет".split()))
LATIN = [("shch", "щ"), ("sh", "ш"), ("ch", "ч"), ("zh", "ж"), ("kh", "х"), ("th", "т"), ("ph", "ф"), ("oo", "у"),
         ("ee", "і"), ("ck", "к"), ("qu", "кв"), ("ya", "я"), ("yu", "ю"), ("ye", "є"), ("yi", "ї")] + list(
         zip("abcdefghijklmnopqrstuvwxyz", "а б к д е ф г х і дж к л м н о п к р с т у в в кс и з".split()))


def form(n, forms):
    if n % 100 in range(11, 15):
        return forms[2]
    return forms[0] if n % 10 == 1 else forms[1] if n % 10 in (2, 3, 4) else forms[2]


def below_1000(n, feminine):
    out = []
    if n >= 100:
        out.append(HUNDREDS[n // 100]); n %= 100
    if n >= 20:
        out.append(TENS[n // 10]); n %= 10
    if n:
        out.append({1: "одна", 2: "дві"}.get(n, ONES_M[n]) if feminine else ONES_M[n])
    return out


def number(n, feminine=False):
    if n == 0:
        return "нуль"
    if n >= 10 ** 12:                                   # nobody needs it: digit by digit
        return " ".join(ONES_M[int(d)] for d in str(n))
    out = []
    for i in range(3, -1, -1):
        part = n // 1000 ** i % 1000
        if part:
            if not (i == 1 and part == 1):
                out += below_1000(part, feminine if i == 0 else i == 1)
            if i:
                out.append(form(part, BIG[i]))
    return " ".join(out)


def _number(m):
    whole, frac, unit = int(m[2]), m[3], (m[4] or "").lower()
    forms = UNITS.get(unit)
    feminine = unit == "грн"
    text = ("мінус " if m[1] else "") + number(whole, feminine)
    if frac:
        text += " кома " + " ".join(["нуль"] * (len(frac) - len(frac.lstrip("0")))
                                    + ([number(int(frac))] if int(frac) else []))
    if forms:
        text += " " + (forms[3] if frac else form(whole, forms))
    return f" {text} "


def _latin(m):
    w = m[0]
    if w.isupper() and len(w) <= 4:
        return " ".join(SPELL[c] for c in w)
    w = w.lower()
    for a, b in LATIN:
        w = w.replace(a, b)
    return w


def speakable(text):
    text = re.sub(r"[’ʼ`´]", "'", text)
    text = re.sub(r"[«»“”„\"()\[\]{}<>]", " ", text)
    text = re.sub(r"(?<!\d)\d{1,3}(?:[ \u00a0]\d{3})+(?!\d)", lambda m: re.sub(r"\s", "", m[0]), text)   # 2 000
    units = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
    text = re.sub(rf"(?<![\w.])(-)?(\d+)(?:[.,](\d+))?(?:\s*({units})(?!\w))?", _number, text, flags=re.I)
    text = re.sub(r"[A-Za-z]+", _latin, text)
    for a, b in SIGNS.items():
        text = text.replace(a, b)
    text = text.replace("…", ".").replace("–", "—").lower()
    text = text.translate(str.maketrans("ыэёъ", "иеоь"))
    text = re.sub(r"[^абвгґдеєжзиіїйклмнопрстуфхцчшщьюя'!,.:;?\s—-]", " ", text)
    return re.sub(r"\s+([,.!?;:])", r"\1", re.sub(r"\s+", " ", text)).strip()
