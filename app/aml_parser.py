"""Parse AML (AutomationML) hardware configuration files exported from TIA Portal."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def parse_aml(path: Path) -> dict:
    tree = ET.parse(path)
    root = tree.getroot()

    stations = []
    for elem in root.iter("InternalElement"):
        type_id = _attr_val(elem, "TypeIdentifier")
        if type_id and type_id.startswith("System:Device."):
            station = _parse_station(elem, type_id)
            if station:
                stations.append(station)

    grand: dict[str, int] = {"di": 0, "do": 0, "ai": 0, "ao": 0}
    for s in stations:
        for k in grand:
            grand[k] += s["totals"][k]

    plc_device = (
        stations[0]["cpu"]["name"]
        if stations and stations[0].get("cpu")
        else (stations[0]["name"] if stations else "PLC_1")
    )

    return {"stations": stations, "grand_totals": grand, "plc_device": plc_device}


def compute_aml_addresses(stations: list[dict]) -> dict[str, list[str]]:
    """Derive sequential PLC addresses from parsed AML station/module data.

    Returns pools per IO type:
        {"DI": ["%I0.0", ...], "DO": ["%Q0.0", ...],
         "AI": ["%IW0", ...],  "AO": ["%QW0", ...]}

    Modules are processed in PositionNumber order across all stations.
    DI/DO use separate bit-addressed byte counters.
    AI/AO use separate word (2-byte) counters.
    """
    pool: dict[str, list[str]] = {"DI": [], "DO": [], "AI": [], "AO": []}
    di_byte = do_byte = ai_byte = ao_byte = 0

    all_modules = []
    for s in stations:
        all_modules.extend(s.get("modules", []))
    all_modules.sort(key=lambda m: m.get("position", 0))

    for mod in all_modules:
        di_ch = mod.get("di", 0)
        do_ch = mod.get("do", 0)
        ai_ch = mod.get("ai", 0)
        ao_ch = mod.get("ao", 0)

        for i in range(di_ch):
            pool["DI"].append(f"%I{di_byte + i // 8}.{i % 8}")
        if di_ch:
            di_byte += (di_ch + 7) // 8

        for i in range(do_ch):
            pool["DO"].append(f"%Q{do_byte + i // 8}.{i % 8}")
        if do_ch:
            do_byte += (do_ch + 7) // 8

        for i in range(ai_ch):
            pool["AI"].append(f"%IW{ai_byte + i * 2}")
        ai_byte += ai_ch * 2

        for i in range(ao_ch):
            pool["AO"].append(f"%QW{ao_byte + i * 2}")
        ao_byte += ao_ch * 2

    return pool


# ── internal helpers ──────────────────────────────────────────────────────────

def _attr_val(elem: ET.Element, name: str) -> str | None:
    for attr in elem.findall("Attribute"):
        if attr.get("Name") == name:
            v = attr.find("Value")
            return v.text if v is not None else None
    return None


def _parse_station(station: ET.Element, type_id: str) -> dict | None:
    device_type = type_id.replace("System:Device.", "")
    rack = next(
        (
            c
            for c in station
            if c.tag == "InternalElement"
            and (_attr_val(c, "TypeIdentifier") or "").startswith("System:Rack.")
        ),
        None,
    )
    if rack is None:
        return None

    cpu = None
    modules: list[dict] = []

    for slot in rack:
        if slot.tag != "InternalElement":
            continue
        dit = _attr_val(slot, "DeviceItemType")
        type_name = _attr_val(slot, "TypeName") or slot.get("Name", "")
        raw_oid = _attr_val(slot, "TypeIdentifier") or ""
        order_number = raw_oid.removeprefix("OrderNumber:")
        position = int(_attr_val(slot, "PositionNumber") or 0)

        if dit == "CPU":
            cpu = {
                "name": slot.get("Name", ""),
                "type_name": type_name,
                "order_number": order_number,
                "ip": _extract_ip(slot),
            }
        elif dit == "Accessory":
            continue
        else:
            channels = _count_channels(slot)
            category = _classify(type_name, channels)
            modules.append(
                {
                    "position": position,
                    "name": slot.get("Name", ""),
                    "type_name": type_name,
                    "order_number": order_number,
                    "category": category,
                    **channels,
                }
            )

    modules.sort(key=lambda m: m["position"])

    totals: dict[str, int] = {"di": 0, "do": 0, "ai": 0, "ao": 0}
    for m in modules:
        for k in totals:
            totals[k] += m.get(k, 0)

    return {
        "name": station.get("Name", ""),
        "device_type": device_type,
        "cpu": cpu,
        "modules": modules,
        "totals": totals,
    }


def _extract_ip(cpu_elem: ET.Element) -> str:
    for child in cpu_elem.iter("InternalElement"):
        ip = _attr_val(child, "NetworkAddress")
        if ip:
            return ip
    return ""


def _count_channels(module_elem: ET.Element) -> dict[str, int]:
    counts: dict[str, int] = {"di": 0, "do": 0, "ai": 0, "ao": 0}
    for child in module_elem:
        if child.tag != "InternalElement":
            continue
        builtin = _attr_val(child, "BuiltIn")
        if builtin and builtin.lower() == "true":
            for iface in child.findall("ExternalInterface"):
                if "Channel" not in (iface.get("RefBaseClassPath") or ""):
                    continue
                io = _attr_val(iface, "IoType")
                tp = _attr_val(iface, "Type")
                if io == "Input" and tp == "Digital":
                    counts["di"] += 1
                elif io == "Output" and tp == "Digital":
                    counts["do"] += 1
                elif io == "Input" and tp == "Analog":
                    counts["ai"] += 1
                elif io == "Output" and tp == "Analog":
                    counts["ao"] += 1
    return counts


def _classify(type_name: str, channels: dict[str, int]) -> str:
    tn = type_name.lower()
    if "siwarex" in tn:
        return "Siwarex"
    if "busadapter" in tn or "ba2x" in tn or "ba4x" in tn or "ba8x" in tn:
        return "BusAdapter"

    di, do, ai, ao = channels["di"], channels["do"], channels["ai"], channels["ao"]
    total = di + do + ai + ao
    if total == 0:
        return "Other"
    if di and not do and not ai and not ao:
        return "DI"
    if do and not di and not ai and not ao:
        return "DO"
    if ai and not di and not do and not ao:
        return "AI"
    if ao and not di and not do and not ai:
        return "AO"
    return "Mixed"
