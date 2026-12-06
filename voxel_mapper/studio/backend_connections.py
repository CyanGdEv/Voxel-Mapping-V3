"""Metadata-only checks for the actual high-detail reconstruction products."""
import uuid
import xml.etree.ElementTree as ET

import requests


def test(acquisition, key):
    if not key:
        raise ValueError("Save an OS Data Hub project key first")

    job = "backend-check:" + uuid.uuid4().hex

    def get(url, product, params=None):
        acquisition.reserve("os-features-ngd", job)
        try:
            response = requests.get(
                url,
                params=params,
                headers={"key": key},
                timeout=(10, 30),
                allow_redirects=False,
            )
        except requests.RequestException:
            raise ValueError(f"Could not connect to OS {product}; credentials were not logged") from None
        if response.status_code in (401, 403):
            if product == "Features (MasterMap)":
                raise ValueError("OS Features (MasterMap) access was denied for this project key. Check that OS Features API is enabled on the same OS Data Hub project.")
            raise ValueError("OS Features (MasterMap) access is confirmed, but OS NGD access was denied. Check that OS NGD API is enabled on this project and that its terms are accepted.")
        if response.status_code == 429:
            raise ValueError(f"OS {product} check reached a provider rate or quota limit")
        if response.status_code != 200:
            raise ValueError(f"OS {product} metadata service returned HTTP {response.status_code}")
        return response

    response = get(
        "https://api.os.uk/features/v1/wfs",
        "Features (MasterMap)",
        {"service": "WFS", "request": "GetCapabilities", "version": "2.0.0"},
    )
    try:
        names = {
            node.text.split(":")[-1]
            for node in ET.fromstring(response.content).iter()
            if node.tag.endswith("Name") and node.text
        }
    except ET.ParseError:
        raise ValueError("OS Features responded, but its capabilities document could not be read") from None
    needed = {
        "Topography_TopographicArea",
        "Topography_TopographicLine",
        "Topography_TopographicPoint",
    }
    missing = sorted(needed - names)
    if missing:
        raise ValueError(
            "OS Features is reachable, but this key does not advertise the MasterMap Topography datasets needed for generation: "
            + ", ".join(missing)
            + ". Check the project’s product configuration and access terms."
        )

    response = get("https://api.os.uk/features/ngd/ofa/v1/collections", "NGD")
    try:
        collections = response.json().get("collections")
    except (ValueError, AttributeError):
        collections = None
    if not isinstance(collections, list) or not collections:
        raise ValueError("OS Features (MasterMap) is confirmed, but the OS NGD catalogue returned no collections for this key")
    return "OS MasterMap and OS NGD access confirmed. Generation will still enforce coverage, data integrity and request budgets."
