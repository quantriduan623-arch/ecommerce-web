#!/usr/bin/env python
import os
import django
import sys

# Setup Django
sys.path.append(os.path.dirname(__file__))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ProjectB_Final.settings')
django.setup()

from home.models import Order, Item, LineItem
from django.contrib.auth.models import User

def create_sample_orders():
    # Get first user
    try:
        user = User.objects.first()
        if not user:
            print("No users found. Please create a user first.")
            return

        # Get some items
        items = Item.objects.all()[:3]  # Get first 3 items
        if not items:
            print("No items found.")
            return

        # Create a sample order
        order = Order.objects.create(
            user=user,
            status='placed',
            address='123 Test Street, Test Ward, Test District, Test City'
        )

        # Add some line items
        for item in items:
            line_item = LineItem.objects.create(
                item=item,
                title=item.title,
                user=user,
                ordered=True,
                slug=item.slug,
                price_each=item.get_final_price(),
                quantity=1
            )
            order.items.add(line_item)

        order.total_price = order.get_total()
        order.save()

        print(f"Created sample order #{order.id} for user {user.username}")

        # Create another order with different status
        order2 = Order.objects.create(
            user=user,
            status='delivered',
            address='456 Another Street, Another Ward, Another District, Another City'
        )

        for item in items[:2]:  # Add 2 items
            line_item = LineItem.objects.create(
                item=item,
                title=item.title,
                user=user,
                ordered=True,
                slug=item.slug,
                price_each=item.get_final_price(),
                quantity=2
            )
            order2.items.add(line_item)

        order2.total_price = order2.get_total()
        order2.save()

        print(f"Created sample order #{order2.id} for user {user.username}")

    except Exception as e:
        print(f"Error: {e}")

if __name__ == '__main__':
    create_sample_orders()