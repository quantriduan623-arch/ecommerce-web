import csv
import os
from django.core.management.base import BaseCommand
from django.core.files import File
from django.db import transaction
from django.utils.text import slugify
from django.conf import settings

from home.models import Item


class Command(BaseCommand):
    help = "Import items from ProjectB_Final/import/items_import.csv and attach images from media/uploads"

    def add_arguments(self, parser):
        parser.add_argument(
            '--csv',
            help='Path to CSV file (relative to BASE_DIR). Default: ProjectB_Final/import/items_import.csv',
            default=os.path.join('ProjectB_Final', 'import', 'items_import.csv')
        )
        parser.add_argument(
            '--images',
            help='Path to images folder (relative to BASE_DIR). Default: media/uploads',
            default=os.path.join('media', 'uploads')
        )
        parser.add_argument(
            '--update-existing',
            action='store_true',
            help='If set, update existing items with same slug (otherwise skips existing).'
        )

    def handle(self, *args, **options):
        csv_rel = options['csv']
        images_rel = options['images']
        update_existing = options['update_existing']

        csv_path = csv_rel if os.path.isabs(csv_rel) else os.path.join(settings.BASE_DIR, csv_rel)
        images_folder = images_rel if os.path.isabs(images_rel) else os.path.join(settings.BASE_DIR, images_rel)

        if not os.path.exists(csv_path):
            self.stdout.write(self.style.ERROR(f"CSV file not found: {csv_path}"))
            return

        if not os.path.isdir(images_folder):
            self.stdout.write(self.style.WARNING(f"Images folder not found (will still try): {images_folder}"))

        created = 0
        updated = 0
        skipped = 0
        errors = 0

        with open(csv_path, newline='', encoding='utf-8-sig') as csvfile:
            reader = csv.DictReader(csvfile)

            # Fix lỗi BOM (UTF-8 with BOM)
            reader.fieldnames = [fn.replace('\ufeff', '').strip() for fn in reader.fieldnames]

            for i, row in enumerate(reader, start=1):
                try:
                    title = row.get('title', '').strip()
                    price_raw = row.get('price', '').strip()
                    category = row.get('category', '').strip()
                    slug = row.get('slug', '').strip()
                    description = row.get('description', '').strip()
                    image_name = row.get('image', '').strip()
                    discount_raw = row.get('discount', '').strip()

                    if not title:
                        self.stdout.write(self.style.WARNING(f"Line {i}: missing title — skipping"))
                        skipped += 1
                        continue

                    # Parse ints safely
                    try:
                        price = int(price_raw) if price_raw else 0
                    except ValueError:
                        price = 0
                        self.stdout.write(self.style.WARNING(f"Line {i}: invalid price '{price_raw}', set to 0"))

                    try:
                        discount = int(discount_raw) if discount_raw else 0
                    except ValueError:
                        discount = 0
                        self.stdout.write(self.style.WARNING(f"Line {i}: invalid discount '{discount_raw}', set to 0"))

                    if not slug:
                        slug = slugify(title)

                    # Check existing by slug
                    item_qs = Item.objects.filter(slug=slug)
                    if item_qs.exists():
                        if update_existing:
                            item = item_qs.first()
                            item.title = title
                            item.price = price
                            item.category = category
                            item.description = description
                            item.discount = discount
                            action = 'updated'
                        else:
                            self.stdout.write(self.style.NOTICE(f"Line {i}: slug '{slug}' exists — skipped"))
                            skipped += 1
                            continue
                    else:
                        item = Item(
                            title=title,
                            price=price,
                            category=category,
                            slug=slug,
                            description=description,
                            discount=discount
                        )
                        action = 'created'

                    # Attach image if exists
                    image_path = os.path.join(images_folder, image_name) if image_name else None
                    if image_path and os.path.exists(image_path):
                        with open(image_path, 'rb') as f:
                            # Save will save model too
                            # ensure we perform save inside transaction
                            with transaction.atomic():
                                # If item is new, we must save it first to have a pk for file storage in some setups
                                if action == 'created':
                                    item.save()
                                # Save image (this will save the model)
                                item.image.save(image_name, File(f), save=True)
                    else:
                        # No image found: if new, still save the item without image
                        with transaction.atomic():
                            item.save()

                    if action == 'created':
                        created += 1
                    else:
                        updated += 1

                    self.stdout.write(self.style.SUCCESS(f"Line {i}: {action} item '{title}' (slug: {slug})"))
                except Exception as e:
                    errors += 1
                    self.stdout.write(self.style.ERROR(f"Line {i}: error importing '{row.get('title')}' — {e}"))

        self.stdout.write(self.style.SQL_FIELD(f"\nSummary: created={created}, updated={updated}, skipped={skipped}, errors={errors}"))
        self.stdout.write(self.style.SUCCESS("Import finished."))
