# Tokens on TRON that call themselves USDT and are not

[中文](#中文) | [Русский](#русский) | [tokens.csv](data/tokens.csv) | [tokens.json](data/tokens.json)

The real USDT on TRON has one contract address:

```
TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t
```

[Tether names it on its own page](https://tether.to/en/supported-protocols/). Every contract on TRON can answer any name it likes, and the network does not check it. This list holds the contracts that answer "USDT" or "Tether", or a spelling that looks like it, at another address. A script reads them from the chain every day.

<!-- table:start -->
<!-- table:end -->

## What the list says and what it does not

- It says what a contract answered, at which block, and that its address is another one than Tether's.
- It does not say who made a token or why. Some may be tests or honest projects.
- It is not complete. A token that is missing here can still be a copy. Only the contract address decides.
- Some addresses begin and end like the real one (`same_start` and `same_end` in the data count the equal characters). Compare every character.

## Check one yourself

Any public node answers without a key. This asks a contract for its symbol:

```
curl -s https://tron-rpc.publicnode.com/wallet/triggerconstantcontract \
  -d '{"owner_address":"T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb","contract_address":"TEhXmFxTV1g7Ba56q9VLT78YKhQvrtxyd2","function_selector":"symbol()","visible":true}'
```

`constant_result` holds the text in hex. `creation_tx` in the data is the transaction that made the contract, and every explorer shows it.

To check any wallet or token in the browser: [tronergy.io/tron-address-check](https://tronergy.io/tron-address-check).

## Use the data

```python
import json, urllib.request

url = "https://raw.githubusercontent.com/Tronergy/tron-usdt-lookalikes/main/data/tokens.json"
data = json.load(urllib.request.urlopen(url))
copies = {row["contract"] for row in data["tokens"] if row["matches_now"]}
```

In a shop or a bot, accept a payment only when the contract is the real one. Do not use this list as the test: it can only name the copies that we have read.

| Field | Meaning |
| --- | --- |
| `name`, `symbol` | What the contract answers. It can hold strange letters or a web address (`name_has_web_address`). Do not open such an address |
| `kind` | `same`: the name itself. `lookalike`: another spelling, such as UDST or letters of another alphabet |
| `matches_now` | `false` when the contract has changed its name since. The row stays |
| `names_seen` | Each name with the first and last day we read it (JSON only) |
| `created_at`, `creation_tx` | The transaction that made the contract. Empty when another contract made it or the node did not say |
| `holders`, `transfers_30_days` | Counted up to 200. `holders_more` and `transfers_more` say that there are at least that many |
| `checked_at`, `block` | When the name was read |
| `activity_checked_at` | When holders and transfers were read |

[data/addresses.json](data/addresses.json) holds a few published wallets that people look up, with the keys that may sign for them now.

## How it is made

`python3 registry.py find` collects token contracts: those held by large USDT holders and by holders of listed tokens, and those that moved in random blocks of the last 30 days. The wallets are used for that step only and are not saved. `python3 registry.py refresh` asks every known contract for its name and writes the files. Python 3.10 or newer, no packages, no key. It reads from PublicNode and TronGrid, slowly.

## Correct a row

Is a row wrong, or is the token yours and you want to explain it? [Open an issue](https://github.com/Tronergy/tron-usdt-lookalikes/issues/new?template=correct-a-row.yml) with the contract address and something that others can check. The explanation goes into `note` through `data/corrections.json`. A missing token can be sent the same way. Please do not post names of people, private keys or recovery phrases.

## 中文

波场上真正的 USDT 只有一个合约地址：`TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t`，以 [Tether 官网](https://tether.to/en/supported-protocols/)为准。任何合约都可以自称 USDT，网络不会核实。本列表收录名称或符号为 USDT、Tether 或写法相近，但合约地址不同的代币，数据每天从链上读取。列表并不完整，也不判断代币由谁创建、出于什么目的。请逐个字符核对合约地址，有些地址的开头和结尾与真合约相同。如需更正，请提交 issue。

## Русский

У настоящего USDT в сети TRON один адрес контракта: `TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t`, его называет [сам Tether](https://tether.to/en/supported-protocols/). Любой контракт может назвать себя USDT, сеть это не проверяет. Здесь собраны токены с именем USDT, Tether или похожим написанием, но с другим адресом контракта. Скрипт читает их из сети каждый день. Список неполный и не говорит, кто и зачем создал токен. Сверяйте адрес целиком: у некоторых копий начало и конец такие же, как у настоящего. Нашли ошибку? Откройте issue.

## License

Code: [MIT](LICENSE). Data in `data/`: [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), free to use without asking. Made by [Tronergy](https://tronergy.io). We rent out TRON energy and have no connection to Tether.
