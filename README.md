# Jumbo for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

Unofficial Home Assistant custom integration for **Jumbo** (Dutch supermarket).
Brings your Jumbo shopping list ("lijstje") into Home Assistant as a `todo`
list, adds basket sensors and ships services so you can fill your basket from
automations or voice commands.

> Not affiliated with Jumbo Supermarkten. Uses the undocumented GraphQL API of
> the jumbo.com web app with your own session cookies. It can break at any
> time — use at your own risk.

## Features

| Entity / service | What it does |
| --- | --- |
| `todo.jumbo_boodschappenlijst` | Your Jumbo shopping list. Create, check off, rename and delete items from HA; works with Assist ("voeg cottage cheese toe aan mijn lijst"). |
| `sensor.jumbo_mandje_totaal` | Total price of your current basket (with a `lines` attribute listing every product). |
| `sensor.jumbo_mandje_producten` | Number of products in the basket. |
| `sensor.jumbo_volgende_bezorging` | Date of the next open Jumbo order (plus order id, status and amount). |
| `jumbo.add_to_basket` | Add a product to the basket — by `sku`, or by `term` (resolved from your order history first, then product search). |
| `jumbo.add_to_list` | Add a free-text item to the shopping list. |
| `jumbo.search` | Search products (returns matches, changes nothing). |
| `jumbo.habit` | "What do I usually buy for *melk*?" — your recent orders ranked by frequency. |

Polling interval: 5 minutes.

## Installation (HACS)

1. HACS → **Integrations** → ⋯ → **Custom repositories**
2. Add `https://github.com/matrover/ha-jumbo` with category **Integration**
3. Install **Jumbo**, then restart Home Assistant
4. **Settings → Devices & services → Add integration → Jumbo**

Manual install: copy `custom_components/jumbo` into `<config>/custom_components/`
and restart.

## Configuration: session cookies

The integration authenticates with the session cookies of a logged-in
jumbo.com browser session.

1. Log in at <https://www.jumbo.com>.
2. Copy the cookies, either:
   * the JSON file written by the companion CLI
     [`jumbo-helper`](https://github.com/matrover/jumbo-helper)
     (`~/.jumbo/cookies.json`), or
   * from DevTools → **Application → Cookies → https://www.jumbo.com**
     (`auth-session`, `user-session`, `CdId`, …); a `Cookie:` header line works too.
3. Paste that into the **Jumbo session cookies** field of the config flow.

The flow checks the cookies against your account before saving. Cookies expire
after a while (hours to days); when that happens Home Assistant shows a
re-authentication prompt — log in again and paste fresh cookies.

## Services

```yaml
# Add something to the basket by name (uses your order history: "melk" -> the
# exact milk you always buy, otherwise the first search result)
action: jumbo.add_to_basket
data:
  term: halfvolle melk
  quantity: 2

# ... or by sku
action: jumbo.add_to_basket
data:
  sku: "771364CAN"

action: jumbo.add_to_list
data:
  term: cottage cheese
```

`jumbo.search` and `jumbo.habit` return a response (`products` / `matches`),
e.g. usable in Developer tools → Actions.

## How the Jumbo list works

Jumbo's "lijstje" mixes free-text items (`term`) and product lines (`sku`).
Product lines are tied to the basket: the Jumbo app only shows product lines
whose product is in your basket, and it removes sku lines that left the basket.
So:

* a `todo` item created from HA (or via Assist) is a **free-text** line;
* `jumbo.add_to_basket` puts a product in your basket and thereby also on your
  list in the Jumbo app.

## Troubleshooting

* **"invalid_auth" while setting up** — the cookies are from an anonymous
  session. Log in and copy again.
* **Entities go unavailable / reauth prompt** — cookies expired, reauthenticate.
* Debug logs: `custom_components.jumbo: debug`.

## License

MIT — see [LICENSE](LICENSE).
