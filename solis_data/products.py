import csv

# ============================================
# PRODUCT TYPES (Master List)
# ============================================
# Every product type is sold in each product line below. The base price
# is the Stride line's price, so Stride Road Running Shoes cost 129.99,
# the shoes from order 10482.
PRODUCT_TYPES = [
    # Running
    {"name": "Road Running Shoes", "category": "Running", "base_price": 129.99},
    {"name": "Racing Flats", "category": "Running", "base_price": 149.99},
    {"name": "Running Socks", "category": "Running", "base_price": 14.99},
    {"name": "Running Shorts", "category": "Running", "base_price": 34.99},

    # Trail running
    {"name": "Trail Shoes", "category": "Trail Running", "base_price": 139.99},
    {"name": "Trail Vest", "category": "Trail Running", "base_price": 89.99},
    {"name": "Trail Gaiters", "category": "Trail Running", "base_price": 24.99},
    {"name": "Trail Poles", "category": "Trail Running", "base_price": 79.99},

    # Training
    {"name": "Training Shoes", "category": "Training", "base_price": 99.99},
    {"name": "Gym Gloves", "category": "Training", "base_price": 19.99},
    {"name": "Resistance Bands", "category": "Training", "base_price": 24.99},
    {"name": "Training Tee", "category": "Training", "base_price": 29.99},

    # Walking
    {"name": "Walking Shoes", "category": "Walking", "base_price": 89.99},
    {"name": "Walking Socks", "category": "Walking", "base_price": 12.99},
    {"name": "Rain Shell", "category": "Walking", "base_price": 119.99},

    # Outdoor
    {"name": "Daypack", "category": "Outdoor", "base_price": 69.99},
    {"name": "Water Bottle", "category": "Outdoor", "base_price": 19.99},
    {"name": "Headlamp", "category": "Outdoor", "base_price": 39.99},
    {"name": "Insulated Jacket", "category": "Outdoor", "base_price": 179.99},

    # Apparel
    {"name": "Hoodie", "category": "Apparel", "base_price": 59.99},
    {"name": "Leggings", "category": "Apparel", "base_price": 49.99},
    {"name": "Base Layer", "category": "Apparel", "base_price": 44.99},
    {"name": "Cap", "category": "Apparel", "base_price": 22.99},

    # Accessories
    {"name": "Armband", "category": "Accessories", "base_price": 17.99},
    {"name": "Insoles", "category": "Accessories", "base_price": 29.99},
    {"name": "Laces", "category": "Accessories", "base_price": 7.99},

    # Recovery
    {"name": "Foam Roller", "category": "Recovery", "base_price": 34.99},
    {"name": "Massage Ball", "category": "Recovery", "base_price": 14.99},
    {"name": "Compression Sleeves", "category": "Recovery", "base_price": 29.99},
    {"name": "Recovery Sandals", "category": "Recovery", "base_price": 44.99},
]

# ============================================
# PRODUCT LINES
# ============================================
# Each line sells the same product types, priced a little higher or lower.
PRODUCT_LINES = {
    "Stride": 1.00,
    "Summit": 1.20,
    "Glide": 1.10,
    "Pace": 0.90,
    "Tempo": 0.80,
}


def retail_price(base_price, multiplier):
    """Round to the nearest dollar, then end the price in .99"""
    return round(round(base_price * multiplier) - 0.01, 2)


# ============================================
# PRODUCTS
# ============================================
def generate_products():
    products = []

    for line, multiplier in PRODUCT_LINES.items():
        for product_type in PRODUCT_TYPES:
            products.append({
                "product_id": f"P{len(products) + 1:04d}",
                "product_name": f"{line} {product_type['name']}",
                "category": product_type["category"],
                "unit_price": retail_price(product_type["base_price"], multiplier),
                "currency_code": "USD",
                "is_active": True,
            })

    return products


def change_category(products, product_id, category):
    """Return a copy of the catalog with one product moved to another category"""
    return [dict(p, category=category) if p["product_id"] == product_id else p for p in products]


def catalog_changes_feb_10(products):
    """The catalog on February 10, 2026: one product added, one corrected and one removed"""
    added = {
        "product_id": f"P{len(products) + 1:04d}",
        "product_name": "Stride Trail Socks",
        "category": "Trail Running",
        "unit_price": 16.99,
        "currency_code": "USD",
        "is_active": True,
    }
    corrected_id = "P0023"   # Stride Cap, repriced
    removed_id = products[-1]["product_id"]

    catalog = [dict(p, unit_price=24.99) if p["product_id"] == corrected_id else p
               for p in products if p["product_id"] != removed_id]
    return catalog + [added], (added["product_id"], corrected_id, removed_id)


def write_product_reference(products, path, snapshot_date, snapshot_version):
    """Write the catalog system's product reference or snapshot CSV"""
    columns = ["product_id", "product_name", "category", "unit_price",
               "currency_code", "is_active", "snapshot_date", "snapshot_version"]

    with open(path, "w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for product in products:
            writer.writerow([
                product["product_id"],
                product["product_name"],
                product["category"],
                f"{product['unit_price']:.2f}",
                product["currency_code"],
                str(product["is_active"]).lower(),
                snapshot_date,
                snapshot_version,
            ])


if __name__ == "__main__":
    products = generate_products()
    write_product_reference(products, "product_reference_test.csv", "2025-12-31", "v001")

    print(f"Generated {len(products)} products")
    print(f"Categories: {len({p['category'] for p in products})}")
    print(f"Saved to: product_reference_test.csv")
