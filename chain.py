"""Read-only access to two public TRON nodes. No key, no packages, slow on purpose."""
import hashlib
import json
import ssl
import time
import urllib.error
import urllib.request

RPC = 'https://tron-rpc.publicnode.com'
GRID = 'https://api.trongrid.io'
SPACING = {RPC: 0.35, GRID: 1.3}
ALPHABET = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
TRANSFER = 'ddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'

_last = {}


class NoAnswer(Exception):
    """The node gave no usable answer. Never read this as "no"."""


def _checksum(body):
    return hashlib.sha256(hashlib.sha256(body).digest()).digest()[:4]


def to_base58(hex20):
    body = b'\x41' + bytes.fromhex(hex20[-40:])
    number, text = int.from_bytes(body + _checksum(body), 'big'), ''
    while number:
        number, digit = divmod(number, 58)
        text = ALPHABET[digit] + text
    return text


def to_hex(address):
    """The 20 address bytes in hex. ValueError when the address has a typing mistake."""
    if len(address) != 34 or address[0] != 'T' or any(c not in ALPHABET for c in address):
        raise ValueError(f'not a TRON address: {address}')
    number = 0
    for char in address:
        number = number * 58 + ALPHABET.index(char)
    raw = number.to_bytes(25, 'big')
    if raw[0] != 0x41 or _checksum(raw[:21]) != raw[21:]:
        raise ValueError(f'not a TRON address: {address}')
    return raw[1:21].hex()


def request(node, path, body=None, tries=5):
    """One JSON answer. Waits between calls, and longer when the node asks for it."""
    for attempt in range(tries):
        wait = _last.get(node, 0) + SPACING[node] - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(node + path, None if body is None else json.dumps(body).encode(),
                                     {'content-type': 'application/json', 'user-agent': 'tron-usdt-lookalikes'})
        try:
            with urllib.request.urlopen(req, timeout=40, context=_context()) as response:
                answer = json.load(response)
            if not (isinstance(answer, dict) and ('Error' in answer or answer.get('success') is False)):
                return answer
        except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
            pass
        finally:
            _last[node] = time.monotonic()
        time.sleep(6 * (attempt + 1))
    raise NoAnswer(node + path.split('?')[0])


def _context():
    # Python from python.org has no certificates on macOS until a script is run; the system file works.
    context = ssl.create_default_context()
    if not context.get_ca_certs():
        try:
            context.load_verify_locations('/etc/ssl/cert.pem')
        except OSError:
            pass
    return context


def decode_text(result):
    """The text that name() or symbol() returned: a string, or the older bytes32. None when it is neither."""
    raw = bytes.fromhex((result or '').removeprefix('0x'))
    if len(raw) == 32:
        raw = raw.rstrip(b'\0')
    elif len(raw) >= 64 and int.from_bytes(raw[:32], 'big') == 32:
        size = int.from_bytes(raw[32:64], 'big')
        if size > len(raw) - 64:
            return None
        raw = raw[64:64 + size]
    else:
        return None
    try:
        return raw.decode() or None
    except UnicodeDecodeError:
        return None


def decode_number(result):
    raw = (result or '').removeprefix('0x')
    return int(raw, 16) if len(raw) == 64 else None


SELECTORS = {'name': '0x06fdde03', 'symbol': '0x95d89b41', 'decimals': '0x313ce567', 'totalSupply': '0x18160ddd'}


def read_calls(calls, size=40):
    """calls: [(address, field)]. Returns {(address, field): raw result or None}, None when the contract refused."""
    out = {}
    for start in range(0, len(calls), size):
        part = calls[start:start + size]
        body = [{'jsonrpc': '2.0', 'id': i, 'method': 'eth_call',
                 'params': [{'to': '0x' + to_hex(address), 'data': SELECTORS[field]}, 'latest']}
                for i, (address, field) in enumerate(part)]
        answer = request(RPC, '/jsonrpc', body)
        if not isinstance(answer, list) or len(answer) != len(part):
            raise NoAnswer('jsonrpc batch')
        for item in answer:
            out[part[item['id']]] = item.get('result')
    return out


def newest_block():
    raw = request(RPC, '/wallet/getblockbylatestnum', {'num': 1})['block'][0]['block_header']['raw_data']
    return raw['number'], raw['timestamp']
