"""Tokens on TRON that call themselves USDT or Tether and have another contract than Tether's USDT.

python3 registry.py find     look for token contracts that nobody read before
python3 registry.py refresh  read every known token again and write the files in data/
"""
import argparse
import csv
import json
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import chain
from names import USDT, has_web_address, kind_of, same_ends, shown

DATA = Path(__file__).parent / 'data'
FIELDS = ('name', 'symbol', 'decimals', 'totalSupply')
COLUMNS = ['contract', 'name', 'symbol', 'kind', 'matches_now', 'same_start', 'same_end', 'decimals', 'total_supply', 'created_at', 'creation_tx',
           'holders', 'holders_more', 'transfers_30_days', 'transfers_more', 'last_transfer_at', 'activity_checked_at',
           'contract_name', 'first_listed', 'checked_at', 'block', 'note']
PAGE = 200
MONTH = 30 * 86_400_000


def day(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load(name, default):
    path = DATA / name
    return json.loads(path.read_text()) if path.exists() else default


def known_contracts():
    path = DATA / 'contracts-read.txt'
    return set(path.read_text().split()) if path.exists() else set()


def save_contracts(contracts):
    DATA.mkdir(exist_ok=True)
    (DATA / 'contracts-read.txt').write_text('\n'.join(sorted(contracts)) + '\n')


def tokens_held_by(address):
    answer = chain.request(chain.GRID, f'/v1/accounts/{address}', tries=2)
    return {contract for account in answer['data'] for row in account.get('trc20', []) for contract in row}


def holders_of(contract):
    return [address for row in chain.request(chain.GRID, f'/v1/contracts/{contract}/tokens?limit={PAGE}')['data'] for address in row]


def tokens_in_block(number):
    found = set()
    for receipt in chain.request(chain.RPC, '/wallet/gettransactioninfobyblocknum', {'num': number}):
        for log in receipt.get('log', []):
            if log.get('topics', [''])[0] == chain.TRANSFER:
                found.add(chain.to_base58(log['address']))
    return found


def find(accounts, blocks, minutes, pick=random):
    """Token contracts held by large USDT holders and by holders of listed tokens, and contracts seen in random blocks."""
    contracts, end = known_contracts(), time.monotonic() + minutes * 60
    before = len(contracts)
    newest, _ = chain.newest_block()
    for number in pick.sample(range(newest - 28_800 * 30, newest), blocks):
        if time.monotonic() > end:
            break
        try:
            contracts |= tokens_in_block(number)
        except chain.NoAnswer:
            continue
    save_contracts(contracts)
    wallets = []
    # The addresses are used for this look only. They are not printed and not saved.
    for contract in [USDT, *pick.sample(rows := [row['contract'] for row in load('tokens.json', {}).get('tokens', [])], min(10, len(rows)))]:
        try:
            wallets += pick.sample(some := holders_of(contract), min(len(some), accounts if contract == USDT else 3))
        except chain.NoAnswer:
            continue
    read = 0
    for wallet in wallets:
        if time.monotonic() > end:
            break
        try:
            contracts |= tokens_held_by(wallet)
            read += 1
        except chain.NoAnswer:
            continue
    save_contracts(contracts)
    print(f'{read} accounts and up to {blocks} blocks read, {len(contracts) - before} contracts are new, {len(contracts)} in all')


def creation(contract):
    """Time and ID of the transaction that made the contract, or None when the oldest one is of another kind."""
    rows = chain.request(chain.GRID, f'/v1/accounts/{contract}/transactions?limit=1&order_by=block_timestamp,asc')['data']
    if not rows or rows[0].get('raw_data', {}).get('contract', [{}])[0].get('type') != 'CreateSmartContract':
        return None, None
    return day(rows[0]['block_timestamp']), rows[0]['txID']


def activity(contract, now):
    holders = holders_of(contract)
    path = f'/v1/contracts/{contract}/events?event_name=Transfer&limit={PAGE}&order_by=block_timestamp,desc'
    events = chain.request(chain.GRID, path)['data']
    recent = [event for event in events if event['block_timestamp'] > now - MONTH]
    return {
        'holders': len(holders), 'holders_more': len(holders) == PAGE,
        'transfers_30_days': len(recent), 'transfers_more': len(recent) == PAGE,
        'last_transfer_at': day(events[0]['block_timestamp']) if events else None,
        'activity_checked_at': day(now),
    }


def whole(supply, decimals):
    if supply is None or decimals is None or decimals > 77:
        return None
    return str(supply // 10 ** decimals)


def names_seen(old, name, symbol, today):
    """Names change: a contract can answer another name tomorrow. Each name keeps the first and last day we read it."""
    seen = [dict(item) for item in old]
    if seen and (seen[-1]['name'], seen[-1]['symbol']) == (name, symbol):
        seen[-1]['to'] = today
    else:
        seen.append({'name': name, 'symbol': symbol, 'from': today, 'to': today})
    return seen


def refresh():
    contracts = known_contracts() | {USDT}
    block, now = chain.newest_block()
    today = day(now)[:10]
    old = {row['contract']: row for row in load('tokens.json', {}).get('tokens', [])}
    notes = load('corrections.json', {})
    answers = chain.read_calls([(contract, field) for contract in sorted(contracts | set(old)) for field in ('name', 'symbol')])
    texts = {c: (chain.decode_text(answers[(c, 'name')]), chain.decode_text(answers[(c, 'symbol')])) for c in contracts | set(old)}
    if texts[USDT] != ('Tether USD', 'USDT'):
        raise SystemExit(f'The real contract answered {texts[USDT]}. Nothing is written.')
    listed = [c for c, (name, symbol) in texts.items() if c != USDT and (c in old or kind_of(name, symbol))]
    numbers = chain.read_calls([(c, field) for c in [USDT, *listed] for field in ('decimals', 'totalSupply')])

    def amounts(contract):
        decimals = chain.decode_number(numbers[(contract, 'decimals')])
        return decimals, whole(chain.decode_number(numbers[(contract, 'totalSupply')]), decimals)

    rows = []
    for contract in listed:
        name, symbol = texts[contract]
        row = dict(old.get(contract, {'contract': contract, 'first_listed': today, 'created_at': None, 'creation_tx': None}))
        if name is None and symbol is None and contract in old:
            # The contract gave no name this time. The last row stays as it was, with its own date.
            rows.append(row)
            continue
        kind = kind_of(name, symbol)
        decimals, supply = amounts(contract)
        row.update(name=name, symbol=symbol, kind=kind or row.get('kind'), matches_now=kind is not None,
                   decimals=decimals, total_supply=supply, checked_at=day(now), block=block,
                   names_seen=names_seen(row.get('names_seen', []), name, symbol, today), note=notes.get(contract))
        try:
            if not row.get('creation_tx'):
                row['created_at'], row['creation_tx'] = creation(contract)
            if 'contract_name' not in row:
                row['contract_name'] = chain.request(chain.RPC, '/wallet/getcontract', {'value': contract, 'visible': True}).get('name')
            row.update(activity(contract, now))
        except chain.NoAnswer as error:
            print(f'{contract}: no activity this time ({error})')
        rows.append(row)
    rows.sort(key=lambda row: (row['kind'] != 'same', not row['matches_now'], -(row.get('transfers_30_days') or 0), -(row.get('holders') or 0), row['contract']))
    decimals, supply = amounts(USDT)
    write({
        'about': 'Tokens on TRON whose name or symbol is USDT or Tether, or looks like it, and whose contract is not the USDT contract that Tether names. A name proves nothing on TRON: every contract can answer any name.',
        'updated': day(now), 'block': block, 'contracts_read': len(contracts), 'license': 'CC0-1.0',
        'real': {'contract': USDT, 'name': 'Tether USD', 'symbol': 'USDT', 'decimals': decimals, 'total_supply': supply,
                 'source': 'https://tether.to/en/supported-protocols/'},
        'tokens': rows,
    }, watched_addresses(now))


def watched_addresses(now):
    """Published addresses that people look up, with the keys that may sign for them now. The list is made by hand."""
    out = []
    for item in load('addresses.json', {}).get('addresses', []):
        try:
            account = chain.request(chain.RPC, '/wallet/getaccount', {'address': item['address'], 'visible': True})
        except chain.NoAnswer:
            out.append(item)
            continue
        owner = account.get('owner_permission', {})
        out.append({'address': item['address'], 'why': item['why'], 'type': 'contract' if account.get('type') == 'Contract' else 'wallet',
                    'owner_threshold': owner.get('threshold'), 'owner_keys': owner.get('keys', []), 'checked_at': day(now)})
    return out


def cell(value):
    """A spreadsheet must not run a token name as a formula."""
    text = '' if value is None else str(value).lower() if isinstance(value, bool) else str(value)
    return "'" + text if re.match(r'[=+\-@\t\r]', text) else text


def number(value, more=False):
    return '' if value is None else f'{value:,}' + (' or more' if more else '')


def table(tokens):
    lines = ['| Contract | Name | Symbol | Decimals | Created | Holders | Transfers in 30 days |', '| --- | --- | --- | ---: | --- | ---: | ---: |']
    for row in tokens:
        name, symbol = (re.sub(r'([\\|`*_<>\[\]])', r'\\\1', shown(row[key])).strip() for key in ('name', 'symbol'))
        lines.append(f"| `{row['contract']}` | {name} | {symbol} | {'' if row['decimals'] is None else row['decimals']} | {(row['created_at'] or '')[:10]} "
                     f"| {number(row.get('holders'), row.get('holders_more'))} | {number(row.get('transfers_30_days'), row.get('transfers_more'))} |")
    return '\n'.join(lines)


def write(registry, addresses):
    DATA.mkdir(exist_ok=True)
    for row in registry['tokens']:
        row['same_start'], row['same_end'] = same_ends(row['contract'])
        row['name_has_web_address'] = has_web_address(row['name']) or has_web_address(row['symbol'])
    (DATA / 'tokens.json').write_text(json.dumps(registry, ensure_ascii=False, indent=1) + '\n')
    (DATA / 'addresses.json').write_text(json.dumps({'updated': registry['updated'], 'addresses': addresses}, ensure_ascii=False, indent=1) + '\n')
    with (DATA / 'tokens.csv').open('w', newline='') as file:
        out = csv.writer(file, lineterminator='\n')
        out.writerow(COLUMNS)
        out.writerows([cell(row.get(column)) for column in COLUMNS] for row in registry['tokens'])
    readme = Path(__file__).parent / 'README.md'
    if readme.exists():
        now = [row for row in registry['tokens'] if row['matches_now']]
        same = [row for row in now if row['kind'] == 'same']
        other = [row for row in now if row['kind'] != 'same']
        text = (f"**{len(now)} tokens** on {registry['updated'][:10]}, from {registry['contracts_read']:,} token contracts read at block {registry['block']:,}.\n\n"
                f"### {len(same)} answer the name USDT or Tether\n\n{table(same)}\n\n### {len(other)} use a changed spelling\n\n{table(other)}")
        page = readme.read_text()
        head, rest = page.split('<!-- table:start -->')
        readme.write_text(f"{head}<!-- table:start -->\n{text}\n<!-- table:end -->{rest.split('<!-- table:end -->')[1]}")
    print(f"{len(registry['tokens'])} tokens written")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['find', 'refresh'])
    parser.add_argument('--accounts', type=int, default=60)
    parser.add_argument('--blocks', type=int, default=200)
    parser.add_argument('--minutes', type=float, default=20)
    options = parser.parse_args()
    if options.command == 'find':
        find(options.accounts, options.blocks, options.minutes)
    else:
        refresh()
