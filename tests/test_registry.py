import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parents[1]))
import chain
import names
import registry

ROOT = Path(__file__).parents[1]
COPY = 'TEhXmFxTV1g7Ba56q9VLT78YKhQvrtxyd2'
OTHER = 'TXJgMdjVX5dKiQaUi9QobwNxtSQaFqccvd'


def text(value):
    raw = value.encode()
    return '0x' + (32).to_bytes(32, 'big').hex() + len(raw).to_bytes(32, 'big').hex() + raw.ljust((len(raw) + 31) // 32 * 32, b'\0').hex()


def word(value):
    return '0x' + value.to_bytes(32, 'big').hex()


class Addresses(unittest.TestCase):
    def test_there_and_back(self):
        self.assertEqual(chain.to_hex(names.USDT), 'a614f803b6fd780986a42c78ec9c7f77e6ded13c')
        self.assertEqual(chain.to_base58('0x' + chain.to_hex(COPY)), COPY)

    def test_private_key_number_one(self):
        self.assertEqual(chain.to_base58('7e5f4552091a69125d5dfcb7b8c2659029395bdf'), 'TMVQGm1qAQYVdetCeGRRkTWYYrLXuHK2HC')

    def test_a_typing_mistake_is_refused(self):
        for bad in (names.USDT[:-1] + 'u', names.USDT[:-1], names.USDT.lower(), '', '0x' + 'a' * 32):
            with self.assertRaises(ValueError):
                chain.to_hex(bad)


class Texts(unittest.TestCase):
    def test_reads_both_forms(self):
        self.assertEqual(chain.decode_text(text('Tether USD')), 'Tether USD')
        self.assertEqual(chain.decode_text('0x' + b'USDT'.ljust(32, b'\0').hex()), 'USDT')

    def test_no_text_is_none(self):
        for bad in (None, '0x', text(''), '0x' + 'ff' * 32, '0x' + (32).to_bytes(32, 'big').hex() + (999).to_bytes(32, 'big').hex()):
            self.assertIsNone(chain.decode_text(bad))


class Kinds(unittest.TestCase):
    def test_the_name_itself(self):
        for name, symbol in (('Tether USD', 'USDT'), ('USDT ', 'X'), ('Anything', 'usdt'), ('USDT', 'Tether'), (None, 'USDT'), ('Tether USDT', None)):
            self.assertEqual(names.kind_of(name, symbol), 'same', (name, symbol))

    def test_a_changed_spelling(self):
        for name, symbol in (('UDST', 'UDST'), ('Tethor US..', 'U SDT'), ('T e t h e r', 'U S D T'), ('GGG', 'US\u200cDT'), ('USDŦ', 'USDŦ'),
                             ('x', 'USD₮'), ('x', 'UЅDТ'), ('x', '\uff35\uff33\uff24\uff34'), ('T ė t ĥ ė r', 'U ṣ d t'), ('x', 'USDT 人')):
            self.assertEqual(names.kind_of(name, symbol), 'lookalike', (name, symbol))

    def test_other_tokens_stay_out(self):
        for name, symbol in (('JTOKEN_USDT', 'jUSDT'), ('Staked USDT', 'stUSDT'), ('Wrapped USDT', 'WUSDT'), ('TetherToken', 'CNHt'), ('Tether Gold', 'XAUt'),
                             ('TrueUSD', 'TUSD'), ('USD Coin', 'USDC'), ('Decentralized USD', 'USDD'), ('Sun.io 2Pool USDD/USDT', '2USDLP'), (None, None), ('', '')):
            self.assertIsNone(names.kind_of(name, symbol), (name, symbol))

    def test_a_web_address_is_not_shown(self):
        for bad in ('Notice_FBI-AML.COM', 'claim at https://x', 'usdt . top', 't.me/abc'):
            self.assertIn('left out', names.shown(bad))
        self.assertEqual(names.shown('Tethor US..'), 'Tethor US..')
        self.assertEqual(names.shown('US\u200cDT'), 'USDT')

    def test_same_ends(self):
        self.assertEqual(names.same_ends('TR7NKZVUjuK6udGYNPoCAwpsshD8fhLj6t'), (4, 4))
        self.assertEqual(names.same_ends(COPY), (1, 0))


class Files(unittest.TestCase):
    def test_a_spreadsheet_never_runs_a_name(self):
        for bad in ('=1+1', '+1', '-1', '@x'):
            self.assertEqual(registry.cell(bad)[0], "'")
        self.assertEqual([registry.cell(value) for value in (None, True, 6, 'USDT')], ['', 'true', '6', 'USDT'])

    def test_names_seen_keeps_the_history(self):
        seen = registry.names_seen([], 'UDST', 'UDST', '2026-12-30')
        seen = registry.names_seen(seen, 'UDST', 'UDST', '2026-12-31')
        seen = registry.names_seen(seen, 'USDT', 'USDT', '2027-01-01')
        self.assertEqual([(item['symbol'], item['from'], item['to']) for item in seen], [('UDST', '2026-12-30', '2026-12-31'), ('USDT', '2027-01-01', '2027-01-01')])


class Refresh(unittest.TestCase):
    """A whole run against answers written by hand."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.answers = {names.USDT: ('Tether USD', 'USDT', 6, 9_000_000), COPY: ('USDT', 'USDT', 6, 5_000_000), OTHER: ('JTOKEN_USDT', 'jUSDT', 8, 1)}
        self.silent = False
        (self.data / 'contracts-read.txt').write_text(f'{COPY}\n{OTHER}\n')
        (self.data / 'addresses.json').write_text(json.dumps({'addresses': [{'address': COPY, 'why': 'test'}]}))
        for target, value in ((registry, {'DATA': self.data}), (chain, {'request': self.request})):
            patch = mock.patch.multiple(target, **value)
            patch.start()
            self.addCleanup(patch.stop)

    def request(self, node, path, body=None, tries=5):
        if path == '/jsonrpc':
            fields = {selector: i for i, selector in enumerate(chain.SELECTORS.values())}
            out = []
            for call in body:
                contract, field = chain.to_base58(call['params'][0]['to']), fields[call['params'][0]['data']]
                value = self.answers[contract]
                out.append({'id': call['id'], 'result': None if value is None else text(value[field]) if field < 2 else word(value[field])})
            return out[::-1]
        if path.endswith('getblockbylatestnum'):
            return {'block': [{'block_header': {'raw_data': {'number': 100, 'timestamp': 1_798_671_444_000}}}]}
        if path.endswith('getcontract'):
            return {'name': 'UDST'}
        if path.endswith('getaccount'):
            return {'type': 'Contract'}
        if self.silent:
            raise chain.NoAnswer('test')
        if '/transactions' in path:
            return {'data': [{'txID': 'ab', 'block_timestamp': 1_792_158_039_000, 'raw_data': {'contract': [{'type': 'CreateSmartContract'}]}}]}
        if '/tokens' in path:
            return {'data': [{f'T{i}': '1'} for i in range(200)]}
        return {'data': [{'block_timestamp': 1_798_671_000_000}, {'block_timestamp': 1_700_000_000_000}]}

    def run_it(self):
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(registry, '__file__', str(self.data / 'x.py')):
            registry.refresh()
        return json.loads((self.data / 'tokens.json').read_text())

    def test_only_the_copy_is_listed_with_its_proof(self):
        out = self.run_it()
        self.assertEqual([row['contract'] for row in out['tokens']], [COPY])
        row = out['tokens'][0]
        self.assertEqual((row['kind'], row['decimals'], row['total_supply'], row['created_at'], row['creation_tx'], row['contract_name']),
                         ('same', 6, '5', '2026-10-16T13:40:39Z', 'ab', 'UDST'))
        self.assertEqual((row['holders'], row['holders_more'], row['transfers_30_days'], row['transfers_more']), (200, True, 1, False))
        self.assertEqual(out['real']['contract'], names.USDT)
        with (self.data / 'tokens.csv').open() as file:
            self.assertEqual([line['contract'] for line in csv.DictReader(file)], [COPY])

    def test_a_new_name_keeps_the_row_and_says_so(self):
        self.run_it()
        self.answers[COPY] = ('Neyro', 'NEY', 6, 5_000_000)
        row = self.run_it()['tokens'][0]
        self.assertFalse(row['matches_now'])
        self.assertEqual([item['name'] for item in row['names_seen']], ['USDT', 'Neyro'])

    def test_silence_never_removes_or_empties_a_row(self):
        before = self.run_it()['tokens'][0]
        self.silent, self.answers[COPY] = True, (*self.answers[COPY][:2], 6, 7_000_000)
        row = self.run_it()['tokens'][0]
        self.assertEqual((row['holders'], row['created_at'], row['total_supply']), (before['holders'], before['created_at'], '7'))
        self.answers[COPY] = None
        self.assertEqual(self.run_it()['tokens'][0], row)

    def test_a_wrong_answer_about_the_real_contract_stops_everything(self):
        self.answers[names.USDT] = ('Other', 'USDT', 6, 1)
        with self.assertRaises(SystemExit):
            self.run_it()
        self.assertFalse((self.data / 'tokens.json').exists())


class Published(unittest.TestCase):
    """The files in data/ as they are now."""

    def test_rows_are_whole(self):
        path = ROOT / 'data/tokens.json'
        if not path.exists():
            self.skipTest('no data yet')
        out = json.loads(path.read_text())
        contracts = [row['contract'] for row in out['tokens']]
        self.assertEqual(len(contracts), len(set(contracts)))
        self.assertNotIn(names.USDT, contracts)
        for row in out['tokens']:
            chain.to_hex(row['contract'])
            self.assertEqual(row['matches_now'], names.kind_of(row['name'], row['symbol']) is not None, row['contract'])

    def test_nobody_is_accused(self):
        for file in [ROOT / 'README.md', ROOT / 'names.py', ROOT / 'registry.py', ROOT / 'data/addresses.json']:
            if file.exists():
                self.assertNotRegex(file.read_text().lower(), r'scammer|criminal|\bthief|мошенник|骗子', file.name)


if __name__ == '__main__':
    unittest.main()
