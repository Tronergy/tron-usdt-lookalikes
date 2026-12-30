"""Does a token call itself USDT or Tether? Only the text is judged, never the people behind it."""
import re
import unicodedata

USDT = 'TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t'
NAMES = {'usdt', 'tether', 'tetherusd', 'tetherusdt', 'usdttether', 'usdtether'}
EXACT = {'usdt', 'tether', 'tether usd', 'tetherusd', 'tether usdt', 'tetherusdt'}
SWAPPED = {'udst', 'ustd', 'sudt'}
# Letters of other alphabets that look like the letters of "Tether USD".
SAME_SHAPE = str.maketrans({
    'т': 't', 'τ': 't', '₮': 't', 'ŧ': 't', 'ƭ': 't', 'ț': 't', 'ţ': 't', 'ꓔ': 't', 'ᴛ': 't',
    'е': 'e', 'ё': 'e', 'ε': 'e', 'є': 'e', 'ҽ': 'e', 'ꓰ': 'e', 'ᴇ': 'e',
    'һ': 'h', 'н': 'h', 'η': 'h', 'ꓧ': 'h', 'ʜ': 'h',
    'г': 'r', 'ꓣ': 'r', 'ʀ': 'r',
    'υ': 'u', 'ս': 'u', 'ц': 'u', 'ꓴ': 'u', 'ᴜ': 'u', 'μ': 'u',
    'ѕ': 's', 'ꓢ': 's', 'ꜱ': 's', '$': 's', '5': 's',
    'ԁ': 'd', 'đ': 'd', 'ɗ': 'd', 'ð': 'd', 'ꓓ': 'd', 'ᴅ': 'd',
})


def plain(text):
    """Lower case letters and digits only, with letters of other alphabets replaced by those they look like."""
    folded = unicodedata.normalize('NFKC', text or '').lower().translate(SAME_SHAPE)
    folded = ''.join(c for c in unicodedata.normalize('NFKD', folded) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]', '', folded)


def one_letter_off(text, target):
    """One letter replaced, added or missing."""
    if text == target or abs(len(text) - len(target)) > 1:
        return False
    if len(text) == len(target):
        return sum(a != b for a, b in zip(text, target)) == 1
    short, long = sorted((text, target), key=len)
    return any(long[:i] + long[i + 1:] == short for i in range(len(long)))


def kind_of(name, symbol):
    """'same' for the name itself, 'lookalike' for a changed spelling, None for every other token."""
    texts = [name or '', symbol or '']
    if any(re.sub(r'\s+', ' ', text).strip().lower() in EXACT for text in texts):
        return 'same'
    short = [plain(text) for text in texts]
    if any(text in NAMES or text in SWAPPED for text in short):
        return 'lookalike'
    if any(one_letter_off(text, target) for text in short for target in ('tether', 'tetherusd', 'tetherusdt')):
        return 'lookalike'
    return None


def same_ends(contract):
    """How many characters at the start and at the end are those of the real contract."""
    def run(pairs):
        count = 0
        for a, b in pairs:
            if a != b:
                break
            count += 1
        return count
    return run(zip(contract, USDT)), run(zip(reversed(contract), reversed(USDT)))


def has_web_address(text):
    return bool(re.search(r'https?:|www\.|t\.me|[\w-]+\s?\.\s?(com|net|org|io|app|xyz|top|vip|cc|me|site|online|live|pro|info|finance|link|club|shop|one|co|ru|cn)\b', text or '', re.I))


def shown(text):
    """The text for a page. A web address inside a token name is advertising of a stranger, so it is left out."""
    if text is None:
        return ''
    if has_web_address(text):
        return '(contains a web address, left out)'
    return ''.join(c for c in text if unicodedata.category(c)[0] != 'C')
