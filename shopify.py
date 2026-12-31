import os
import re

import httpx

QUERY = """query TestOrder($id: ID!) {
 order(id:$id) {
   test name displayFulfillmentStatus customer { id }
   fulfillments(first:5) { trackingInfo { company number } }
 }
}"""


def tracking():
    domain = os.getenv("SHOPIFY_DOMAIN", "")
    if not re.fullmatch(r"[a-z0-9-]+\.myshopify\.com", domain):
        return None
    try:
        data = (
            httpx.post(
                f"https://{domain}/admin/api/2026-10/graphql.json",
                headers={"X-Shopify-Access-Token": os.environ["SHOPIFY_TOKEN"]},
                json={
                    "query": QUERY,
                    "variables": {
                        "id": "gid://shopify/Order/" + os.environ["SHOPIFY_TEST_ORDER"]
                    },
                },
                timeout=8,
            )
            .raise_for_status()
            .json()
        )
        o = data["data"]["order"]
        if (
            data.get("errors")
            or o["test"] is not True
            or o["customer"]["id"]
            != "gid://shopify/Customer/" + os.environ["SHOPIFY_TEST_CUSTOMER"]
        ):
            return None
        numbers = [
            f"{v['company'] or 'Carrier'} {v['number']}"
            for f in o["fulfillments"]
            for v in f["trackingInfo"]
            if v["number"]
        ]
        return " · ".join(
            [
                f"Shopify test order {o['name']}",
                o["displayFulfillmentStatus"].replace("_", " ").title(),
                *numbers,
            ]
        )
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return None
