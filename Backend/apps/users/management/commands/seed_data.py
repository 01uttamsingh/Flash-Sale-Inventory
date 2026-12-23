import uuid
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.users.models import User
from apps.inventory.models import Product, FlashSale
from apps.orders.models import Order


PRODUCTS = [
    {"name": "Wireless Headphones",  "sku": "WH-001", "price": "149.99", "stock": 500},
    {"name": "Mechanical Keyboard",  "sku": "MK-002", "price": "89.99",  "stock": 300},
    {"name": "USB-C Hub 7-in-1",     "sku": "UC-003", "price": "49.99",  "stock": 400},
    {"name": "Webcam 4K",            "sku": "WC-004", "price": "129.99", "stock": 200},
    {"name": "Laptop Stand",         "sku": "LS-005", "price": "39.99",  "stock": 600},
    {"name": "Noise Cancelling Mic", "sku": "NM-006", "price": "79.99",  "stock": 250},
    {"name": "LED Desk Lamp",        "sku": "DL-007", "price": "34.99",  "stock": 700},
    {"name": "Ergonomic Mouse",      "sku": "EM-008", "price": "59.99",  "stock": 350},
    {"name": "Monitor Light Bar",    "sku": "ML-009", "price": "44.99",  "stock": 450},
    {"name": "Smart Power Strip",    "sku": "SP-010", "price": "29.99",  "stock": 800},
]

USERNAMES = [
    "om", "bimo", "chandan", "devesh", "dheeraj",
    "ashish", "lala", "smart", "yung", "mcstan",
]


class Command(BaseCommand):
    help = "Seed 10 users, 10 products, 2 flash sales, and 100 orders."

    def handle(self, *args, **kwargs):
        self.stdout.write("── Seeding users ──")
        users = self._seed_users()

        self.stdout.write("── Seeding products ──")
        products = self._seed_products()

        self.stdout.write("── Seeding flash sales ──")
        self._seed_flash_sales(products)

        self.stdout.write("── Seeding orders ──")
        self._seed_orders(users, products)

        self.stdout.write(self.style.SUCCESS("✔ Seed complete."))
        self.stdout.write("")
        self.stdout.write("── Login credentials ──")
        for u in USERNAMES:
            self.stdout.write(f"  username: {u:<10}  password: {u}")

    # ── Users ────────────────────────────────────────────────────────────────

    def _seed_users(self):
        users = []
        for username in USERNAMES:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": f"{username}@flashsale.dev",
                    "is_active": True,
                },
            )
            if created:
                user.set_password(username)   # password == username
                user.save()
                self.stdout.write(f"  created  {username}")
            else:
                self.stdout.write(f"  exists   {username}")
            users.append(user)
        return users

    # ── Products ─────────────────────────────────────────────────────────────

    def _seed_products(self):
        products = []
        for p in PRODUCTS:
            product, created = Product.objects.get_or_create(
                sku=p["sku"],
                defaults={
                    "name": p["name"],
                    "price": Decimal(p["price"]),
                    "stock_quantity": p["stock"],
                    "is_active": True,
                },
            )
            label = "created" if created else "exists "
            self.stdout.write(f"  {label}  {product.name}")
            products.append(product)
        return products

    # ── Flash Sales ───────────────────────────────────────────────────────────

    def _seed_flash_sales(self, products):
        now = timezone.now()

        # Active flash sale on product 0
        fs1, c1 = FlashSale.objects.get_or_create(
            product=products[0],
            defaults={
                "sale_price": Decimal("99.99"),
                "start_time": now - timedelta(hours=1),
                "end_time": now + timedelta(hours=23),
                "max_quantity_per_user": 2,
                "is_active": True,
            },
        )
        self.stdout.write(f"  {'created' if c1 else 'exists '} flash sale → {products[0].name} @ 99.99")

        # Upcoming flash sale on product 1
        fs2, c2 = FlashSale.objects.get_or_create(
            product=products[1],
            defaults={
                "sale_price": Decimal("59.99"),
                "start_time": now + timedelta(hours=2),
                "end_time": now + timedelta(hours=26),
                "max_quantity_per_user": 1,
                "is_active": True,
            },
        )
        self.stdout.write(f"  {'created' if c2 else 'exists '} flash sale → {products[1].name} @ 59.99")

    # ── Orders ────────────────────────────────────────────────────────────────

    def _seed_orders(self, users, products):
        created_count = 0
        attempts = 0

        while created_count < 100 and attempts < 300:
            attempts += 1
            user = random.choice(users)
            product = random.choice(products)
            quantity = random.randint(1, 3)
            unit_price = product.price
            total_price = unit_price * quantity

            Order.objects.create(
                user=user,
                product=product,
                quantity=quantity,
                unit_price=unit_price,
                total_price=total_price,
                status=random.choice([
                    Order.Status.CONFIRMED,
                    Order.Status.CONFIRMED,
                    Order.Status.CONFIRMED,
                    Order.Status.CANCELLED,
                ]),
                idempotency_key=str(uuid.uuid4()),
            )
            created_count += 1

        self.stdout.write(f"  created  {created_count} orders")
