"""Jumbo GraphQL client (sync, stdlib only).

Uses the session cookies of the jumbo.com web app, exactly like the
`jumbo-helper` CLI (https://github.com/matrover/jumbo-helper).
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

GRAPHQL_URL = "https://www.jumbo.com/api/graphql"
SEARCH_URL = "https://www.jumbo.com/producten/"
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)
TIMEOUT = 30


class JumboApiError(Exception):
    """Generic API error."""


class JumboAuthError(JumboApiError):
    """Cookies are missing, expired or not accepted (anonymous session)."""


# --------------------------------------------------------------------------- #
# Cookie helpers
# --------------------------------------------------------------------------- #

def cookie_header(cookies: dict[str, str]) -> str:
    return "; ".join(f"{k}={v}" for k, v in cookies.items())


def parse_cookies(text: str) -> dict[str, str]:
    """Accept a cookies.json body, a bare JSON object or a Cookie header line."""
    text = (text or "").strip()
    if not text:
        raise ValueError("empty cookie input")
    if text.startswith("{"):
        data = json.loads(text)
        if isinstance(data, dict) and isinstance(data.get("cookies"), dict):
            data = data["cookies"]
        if not isinstance(data, dict):
            raise ValueError("unexpected JSON shape")
        out = {str(k): str(v) for k, v in data.items() if v is not None}
    else:
        out = {}
        for part in text.split(";"):
            part = part.strip()
            if not part or "=" not in part:
                continue
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    if "auth-session" not in out and "user-session" not in out:
        raise ValueError("no Jumbo session cookie found (auth-session/user-session)")
    return out


# --------------------------------------------------------------------------- #
# GraphQL queries
# --------------------------------------------------------------------------- #

CHECK_AUTH_QUERY = """
query CheckCustomer {
  customerLists: productLists(query: {type: CUSTOMER}, pagination: {offset: 0, limit: 1}) {
    total
  }
}
"""

PRODUCT_QUERY = """
query productDetail($sku: String!) {
  product(sku: $sku) {
    id sku title subtitle brand canonicalUrl
    price { price promoPrice }
    availability { isAvailable label }
  }
}
"""

BASKET_QUERY = """
{
  activeBasket {
    ... on ActiveBasketResult {
      basket {
        id totalProductCount type
        lines {
          sku id quantity
          details { sku title subtitle price { price promoPrice } }
        }
      }
    }
    ... on BasketError { errorMessage reason }
  }
}
"""

ADD_BASKET_MUTATION = """
mutation AddBasketLines($input: AddBasketLinesInput!) {
  addBasketLines(input: $input) {
    ... on Basket { id totalProductCount lines { id sku quantity details { sku title } } }
    ... on Error { reason errorMessage friendlyMessage }
  }
}
"""

REMOVE_BASKET_MUTATION = """
mutation RemoveBasketLines($input: RemoveBasketLinesInput!) {
  removeBasketLines(input: $input) {
    ... on Basket { id totalProductCount }
    ... on Error { reason errorMessage friendlyMessage }
  }
}
"""

SHOPPING_LIST_QUERY = """
query GetShoppingList {
  shoppingList {
    __typename
    ... on ShoppingList { isActive items { id term sku completed } }
    ... on ShoppingListError { reason errorMessage }
  }
}
"""

TOGGLE_SHOPPING_LIST = """
mutation toggleShoppingList($input: ToggleShoppingListInput!) {
  toggleShoppingList(input: $input) {
    __typename
    ... on ShoppingListState { isActive }
    ... on ShoppingListError { reason errorMessage }
  }
}
"""

EDIT_SHOPPING_LIST_ITEMS = """
mutation EditShoppingListItems($input: EditShoppingListItemsInput!) {
  editShoppingListItems(input: $input) {
    __typename
    ... on EditShoppingListItemsResult { items { id term sku completed } }
    ... on ShoppingListError { reason errorMessage }
  }
}
"""

REMOVE_SHOPPING_LIST_ITEMS = """
mutation RemoveShoppingListItems($input: RemoveShoppingListItemsInput!) {
  removeShoppingListItems(input: $input) {
    __typename
    ... on ShoppingListItemIdsResult { itemIds }
    ... on ShoppingListError { reason errorMessage }
  }
}
"""

ORDERS_QUERY = """
query OrdersList($input: OrdersV2Input!) {
  ordersV2(input: $input) {
    orders { orderId deliveryDate status totalToPay { amount currency } }
    totalCount
  }
}
"""

ORDER_DETAIL_QUERY = """
query OrderPagesOrder($orderId: Float!) {
  order(orderId: $orderId, options: {mergeItemsWithSameSkuAndPrice: true}) {
    orderId
    deliveryDate
    items { sku quantity unit details { title } }
  }
}
"""


def _unwrap_shopping(result: Any, kind: str) -> dict:
    if not isinstance(result, dict):
        raise JumboApiError(f"empty response while {kind}")
    if str(result.get("__typename", "")).endswith("Error"):
        raise JumboApiError(result.get("errorMessage") or result.get("reason") or f"error while {kind}")
    return result


def _strip_tags(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


class JumboClient:
    """Thin client for the Jumbo web GraphQL API."""

    def __init__(self, cookies: dict[str, str]) -> None:
        self.cookies = dict(cookies or {})
        self._habit_cache: tuple[float, list[dict]] | None = None

    # -- low level ---------------------------------------------------------- #

    def _request(self, req: urllib.request.Request) -> dict:
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as err:
            raise JumboApiError(f"HTTP {err.code}") from err
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise JumboApiError(str(err)) from err
        try:
            return json.loads(raw)
        except json.JSONDecodeError as err:
            raise JumboApiError("invalid JSON response") from err

    def gql(self, query: str, variables: dict | None = None, client: str = "JUMBO_WEB-basket") -> dict:
        body = {"query": query}
        if variables:
            body["variables"] = variables
        req = urllib.request.Request(GRAPHQL_URL, data=json.dumps(body).encode(), method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("User-Agent", UA)
        req.add_header("apollographql-client-name", client)
        req.add_header("apollographql-client-version", "master-v29.2.0-web")
        req.add_header("x-source", client)
        if self.cookies:
            req.add_header("Cookie", cookie_header(self.cookies))
        data = self._request(req)
        errors = data.get("errors")
        if errors:
            raise JumboApiError("; ".join(str(e.get("message", "?")) for e in errors))
        return data.get("data") or {}

    # -- auth check --------------------------------------------------------- #

    def customer_list_total(self) -> int:
        d = self.gql(CHECK_AUTH_QUERY, client="JUMBO_WEB-list")
        return int((d.get("customerLists") or {}).get("total") or 0)

    def check_auth(self) -> bool:
        """True when the cookies belong to a logged-in customer.

        Anonymous sessions see the thousands of public 'community' lists
        (7000+), a real account only sees its own handful.
        """
        total = self.customer_list_total()
        if total > 1000:
            raise JumboAuthError("session is not logged in (expired cookies)")
        return True

    # -- search / products -------------------------------------------------- #

    def search(self, term: str, limit: int = 10) -> list[dict]:
        url = SEARCH_URL + "?" + urllib.parse.urlencode({"searchType": "keyword", "searchTerms": term})
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "nl-NL,nl;q=0.9"})
        if self.cookies:
            req.add_header("Cookie", cookie_header(self.cookies))
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            html = resp.read().decode("utf-8", "ignore")
        parts = html.split("product-results-list-product-card")[1:]
        out, seen = [], set()
        for block in parts:
            m = re.search(r'data-product-id="([^"]+)"', block)
            if not m:
                continue
            sku = m.group(1)
            if sku in seen:
                continue
            seen.add(sku)
            mt = re.search(r'class="title-link"[^>]*>(.*?)</a>', block, re.S)
            ms = re.search(r'data-testid="jum-card-subtitle"[^>]*>(.*?)</div>', block, re.S)
            mp = re.search(r"Prijs:\s*€\s*([0-9.,]+)", block)
            out.append({
                "sku": sku,
                "title": _strip_tags(mt.group(1)) if mt else None,
                "subtitle": _strip_tags(ms.group(1)) if ms else None,
                "price": mp.group(1) if mp else None,
            })
            if len(out) >= limit:
                break
        return out

    def product(self, sku: str) -> dict:
        return self.gql(PRODUCT_QUERY, {"sku": sku}, client="JUMBO_WEB-basket").get("product") or {}

    # -- basket ------------------------------------------------------------- #

    def basket(self) -> dict:
        ab = self.gql(BASKET_QUERY, client="JUMBO_WEB-basket").get("activeBasket") or {}
        if ab.get("errorMessage"):
            raise JumboApiError(str(ab.get("errorMessage")))
        return ab.get("basket") or {}

    def add_to_basket(self, sku: str, quantity: int = 1) -> dict:
        variables = {"input": {"lines": [{"sku": sku, "quantity": quantity}], "type": "ECOMMERCE"}}
        res = self.gql(ADD_BASKET_MUTATION, variables, client="JUMBO_WEB-basket").get("addBasketLines") or {}
        if res.get("errorMessage") or res.get("reason"):
            raise JumboApiError(res.get("errorMessage") or res.get("friendlyMessage") or str(res))
        return res

    def remove_from_basket(self, sku_or_line: str) -> dict:
        b = self.basket()
        line = next(
            (l for l in b.get("lines", []) if l.get("sku") == sku_or_line or l.get("id") == sku_or_line),
            None,
        )
        if not line:
            raise JumboApiError(f"{sku_or_line} is not in the basket")
        res = self.gql(
            REMOVE_BASKET_MUTATION, {"input": {"ids": [line["id"]], "type": "ECOMMERCE"}}, client="JUMBO_WEB-basket"
        ).get("removeBasketLines") or {}
        if res.get("errorMessage") or res.get("reason"):
            raise JumboApiError(res.get("errorMessage") or str(res))
        return res

    # -- shopping list ("lijstje") ------------------------------------------ #

    def shopping_list(self) -> dict:
        res = self.gql(SHOPPING_LIST_QUERY, client="JUMBO_WEB-loyalty").get("shoppingList")
        res = _unwrap_shopping(res, "reading the shopping list")
        return {"isActive": bool(res.get("isActive")), "items": res.get("items") or []}

    def shopping_list_set_active(self, active: bool) -> dict:
        res = self.gql(TOGGLE_SHOPPING_LIST, {"input": {"active": bool(active)}}, client="JUMBO_WEB-loyalty").get(
            "toggleShoppingList"
        )
        return {"isActive": bool(_unwrap_shopping(res, "toggling the shopping list").get("isActive"))}

    def shopping_list_add_items(self, items: list[dict]) -> list[dict]:
        """items: [{'term': str, 'sku'?: str, 'completed'?: bool}]"""
        res = self.gql(
            EDIT_SHOPPING_LIST_ITEMS, {"input": {"items": items}}, client="JUMBO_WEB-loyalty"
        ).get("editShoppingListItems")
        return _unwrap_shopping(res, "editing the shopping list").get("items") or []

    def shopping_list_update_item(self, item_id: str, term: str, completed: bool, sku: str | None = None) -> list[dict]:
        payload: dict[str, Any] = {"id": item_id, "term": term, "completed": bool(completed)}
        if sku:
            payload["sku"] = sku
        return self.shopping_list_add_items([payload])

    def shopping_list_remove_ids(self, ids: list[str]) -> list[str]:
        res = self.gql(
            REMOVE_SHOPPING_LIST_ITEMS, {"input": {"shoppingListItemIds": ids}}, client="JUMBO_WEB-loyalty"
        ).get("removeShoppingListItems")
        return _unwrap_shopping(res, "removing shopping list items").get("itemIds") or ids

    def shopping_list_add_term(self, term: str) -> list[dict]:
        """Add a free-text item (like the 'Voeg iets toe aan je lijstje' box)."""
        cur = self.shopping_list()
        if not cur["isActive"]:
            self.shopping_list_set_active(True)
        existing = {str(i.get("term", "")).strip().lower() for i in cur.get("items", [])}
        if term.strip().lower() in existing:
            return cur.get("items", [])
        self.shopping_list_add_items([{"term": term.strip(), "completed": False}])
        return self.shopping_list().get("items", [])

    def shopping_list_upgrade_item(self, term: str, sku: str) -> list[dict]:
        """Turn a free-text item into a product line and make sure the sku is in the basket."""
        cur = self.shopping_list()
        for it in cur.get("items", []):
            if it.get("sku") == sku:
                return cur.get("items", [])
        match = next(
            (i for i in cur.get("items", []) if not i.get("sku") and str(i.get("term", "")).strip().lower() == term.strip().lower()),
            None,
        )
        title = self.product(sku).get("title") or term
        if match:
            self.shopping_list_update_item(match["id"], title, bool(match.get("completed")), sku=sku)
        else:
            self.shopping_list_add_items([{"term": title, "sku": sku, "completed": False}])
        return self.shopping_list().get("items", [])

    # -- orders / habits ---------------------------------------------------- #

    def orders(self, limit: int = 5) -> list[dict]:
        d = self.gql(ORDERS_QUERY, {"input": {"limit": int(limit)}}, client="JUMBO_WEB-orders")
        return (d.get("ordersV2") or {}).get("orders") or []

    def next_delivery(self) -> dict | None:
        for o in self.orders(5):
            if str(o.get("status", "")).upper() in ("COMPLETED", "CANCELLED", "PICKED_UP"):
                continue
            return o
        return None

    def order_detail(self, order_id: Any) -> dict:
        d = self.gql(ORDER_DETAIL_QUERY, {"orderId": float(order_id)}, client="JUMBO_WEB-orders")
        return d.get("order") or {}

    def habit_items(self, max_orders: int = 10, max_age: int = 6 * 3600) -> list[dict]:
        """Aggregate the last orders per sku: orders count, qty, last date, title."""
        now = time.time()
        if self._habit_cache and now - self._habit_cache[0] < max_age:
            return self._habit_cache[1]
        agg: dict[str, dict] = {}
        for o in self.orders(max_orders):
            try:
                det = self.order_detail(o.get("orderId"))
            except JumboApiError:
                continue
            date = str(det.get("deliveryDate") or o.get("deliveryDate") or "")[:10]
            for it in det.get("items") or []:
                sku = it.get("sku")
                qty = it.get("quantity") or 0
                title = ((it.get("details") or {}) or {}).get("title") or ""
                if not sku or qty <= 0:
                    continue
                a = agg.setdefault(sku, {"sku": sku, "title": title, "orders": 0, "qty": 0, "last": ""})
                a["orders"] += 1
                a["qty"] += qty
                if date > a["last"]:
                    a["last"] = date
                if title:
                    a["title"] = title
        items = sorted(agg.values(), key=lambda x: (-x["orders"], -x["qty"], x["last"]))
        self._habit_cache = (now, items)
        return items

    def habit(self, term: str, limit: int = 5) -> list[dict]:
        """Products the customer usually buys for <term>, most frequent first."""
        t = term.strip().lower()
        words = [w for w in t.split() if len(w) > 2]
        out = []
        for it in self.habit_items():
            title = (it.get("title") or "").lower()
            if (t and t in title) or (words and all(w in title for w in words)):
                out.append(it)
        return out[:limit]

    def resolve_term(self, term: str) -> str:
        """Resolve a spoken term to a sku via order habit, falling back to search."""
        hits = self.habit(term, limit=1)
        if hits:
            return hits[0]["sku"]
        results = self.search(term, limit=1)
        if results:
            return results[0]["sku"]
        raise JumboApiError(f"no product found for '{term}'")
