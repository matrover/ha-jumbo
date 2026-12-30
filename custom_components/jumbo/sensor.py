"""Sensors for the Jumbo integration."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MANUFACTURER
from . import JumboConfigEntry

_BASKET_LINES_ATTR = "lines"


def _unit_cents(details: dict) -> int | None:
    price = (details or {}).get("price") or {}
    value = price.get("promoPrice")
    if value is None:
        value = price.get("price")
    return value


def _basket_cents(basket: dict) -> int:
    total = 0
    for line in basket.get("lines") or []:
        unit = _unit_cents(line.get("details") or {})
        if unit is None:
            continue
        total += int(unit) * int(line.get("quantity") or 0)
    return total


async def async_setup_entry(
    hass: HomeAssistant, entry: JumboConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(
        [
            JumboBasketTotalSensor(entry),
            JumboBasketItemsSensor(entry),
            JumboNextDeliverySensor(entry),
        ]
    )


class _JumboSensor(SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry: JumboConfigEntry, key: str) -> None:
        self._entry = entry
        self._coordinator = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Jumbo",
            manufacturer=MANUFACTURER,
            model="Jumbo account",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._coordinator.async_add_listener(self.async_write_ha_state))

    @property
    def _data(self) -> dict:
        return self._coordinator.data or {}


class JumboBasketTotalSensor(_JumboSensor):
    _attr_translation_key = "basket_total"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, entry: JumboConfigEntry) -> None:
        super().__init__(entry, "basket_total")

    @property
    def native_value(self) -> float:
        return round(_basket_cents((self._data.get("basket") or {})) / 100, 2)

    @property
    def extra_state_attributes(self) -> dict:
        lines = []
        for line in (self._data.get("basket") or {}).get("lines") or []:
            details = line.get("details") or {}
            unit = _unit_cents(details)
            lines.append(
                {
                    "sku": line.get("sku"),
                    "title": details.get("title"),
                    "quantity": line.get("quantity"),
                    "unit_price": round(unit / 100, 2) if unit is not None else None,
                }
            )
        return {_BASKET_LINES_ATTR: lines}


class JumboBasketItemsSensor(_JumboSensor):
    _attr_translation_key = "basket_items"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry: JumboConfigEntry) -> None:
        super().__init__(entry, "basket_items")

    @property
    def native_value(self) -> int:
        return int((self._data.get("basket") or {}).get("totalProductCount") or 0)


class JumboNextDeliverySensor(_JumboSensor):
    _attr_translation_key = "next_delivery"
    _attr_icon = "mdi:truck-delivery-outline"

    def __init__(self, entry: JumboConfigEntry) -> None:
        super().__init__(entry, "next_delivery")

    @property
    def native_value(self) -> str | None:
        order = self._data.get("next_delivery")
        if not order:
            return None
        value = str(order.get("deliveryDate") or "")
        return value[:10] if value else None

    @property
    def extra_state_attributes(self) -> dict:
        order = self._data.get("next_delivery") or {}
        to_pay = order.get("totalToPay") or {}
        return {
            "order_id": order.get("orderId"),
            "status": order.get("status"),
            "total": to_pay.get("amount"),
            "currency": to_pay.get("currency"),
        }
