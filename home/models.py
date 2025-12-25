# pylint: disable=no-member,line-too-long,missing-module-docstring,missing-class-docstring,missing-function-docstring,trailing-newlines
import uuid
from django.conf import settings
from django.db import models
from django.shortcuts import reverse

CATEGORY_CHOICES = (
    ("Burger", "Burger"),
    ("Pizza", "Pizza"),
    ("milk tea", "Milk Tea"),
    ("Fries", "Fries"),
)


class Address(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    street = models.CharField(max_length=255)
    ward = models.CharField(max_length=255)
    district = models.CharField(max_length=255)
    city = models.CharField(max_length=255)
    is_default = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.street}, {self.ward}, {self.district}, {self.city}"

    def save(self, *args, **kwargs):
        if self.is_default:
            Address.objects.filter(user=self.user).exclude(id=self.id).update(
                is_default=False
            )
        super().save(*args, **kwargs)


class Item(models.Model):
    title = models.CharField(max_length=100)
    price = models.IntegerField()
    category = models.CharField(choices=CATEGORY_CHOICES, max_length=10)
    slug = models.SlugField(unique=True)
    description = models.TextField()
    image = models.ImageField()
    discount = models.IntegerField(default=0)

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("home:product", kwargs={"slug": self.slug})

    def get_add_to_cart_url(self):
        return reverse("home:add-to-cart", kwargs={"slug": self.slug})

    def get_remove_from_cart_url(self):
        return reverse("home:remove-from-cart", kwargs={"slug": self.slug})

    def get_final_price(self):
        return int(self.price - self.price * (self.discount / 100))


class Guest(models.Model):
    device = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        return f"{self.device}"


class LineItem(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True
    )
    guest = models.ForeignKey(Guest, on_delete=models.CASCADE, null=True, blank=True)
    item = models.ForeignKey(Item, on_delete=models.CASCADE)
    title = models.CharField(max_length=100, null=True, blank=True)
    ordered = models.BooleanField(default=False)
    quantity = models.IntegerField(default=1)
    slug = models.SlugField(null=True, blank=True)
    price_each = models.FloatField(null=True, blank=True)
    img = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        return f"{self.quantity} of {self.item.title}"

    def get_total_item_price(self):
        return int(self.quantity * self.item.price)

    def get_total_discount_item_price(self):
        return int(self.quantity * self.item.get_final_price())

    def get_amount_saved(self):
        return self.get_total_item_price() - self.get_total_discount_item_price()

    def get_final_price(self):
        return self.get_total_item_price() - self.get_amount_saved()

    def get_name(self):
        return self.item.title


ORDER_STATUS_CHOICES = (
    ("placed", "Đã đặt"),
    ("confirmed", "Đã nhận đơn"),
    ("shipping", "Đang giao hàng"),
    ("delivered", "Đã giao thành công"),
    ("cancelled", "Đã hủy"),
)


class Order(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    items = models.ManyToManyField(LineItem)
    status = models.CharField(
        max_length=255, choices=ORDER_STATUS_CHOICES, default="placed"
    )
    placed_order_at = models.DateTimeField(auto_now_add=True)
    address = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        return f"Order #{self.id}"

    @property
    def order_number(self):
        return f"#DH{self.id:03d}"

    def get_total(self):
        return sum(item.get_final_price() for item in self.items.all())

    def create_payment(self):
        payment = Payment.objects.create(
            user=self.user,
            order_id=self,
            total=self.get_total(),
            address=self.address,
        )
        payment.items.set(self.items.all())
        return payment


class Payment(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    order_id = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True)
    paid = models.BooleanField(default=False)
    total = models.FloatField(null=True, blank=True)
    items = models.ManyToManyField(LineItem)
    address = models.CharField(max_length=255, null=True, blank=True)
    order_placed_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=255, default="pending")

    def __str__(self):
        return f"Payment {self.id}"

    def confirm_payment(self):
        self.paid = True
        self.status = "paid"

        items = LineItem.objects.filter(user=self.user, ordered=False)

        for item in items:
            item.ordered = True
            item.save()

        self.save()
        return self.status

    def get_payment_details(self):
        return self.order_id.items.all()

    def get_total_final_price(self):
        return sum(item.get_final_price() for item in self.items.all())


class Cart(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True
    )
    guest = models.ForeignKey(Guest, on_delete=models.CASCADE, null=True, blank=True)
    items = models.ManyToManyField(LineItem)
    start_date = models.DateTimeField(auto_now_add=True)
    ordered = models.BooleanField(default=False)
    temp_address = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        return self.user.username if self.user else self.guest.device

    def get_products(self):
        return self.items.count()

    def get_total(self):
        return sum(item.get_final_price() for item in self.items.all())

    def get_total_final_price(self):
        return self.get_total()

    def create_order(self):
        order = Order.objects.create(user=self.user)
        order.items.set(self.items.all())
        return order

    def wipe_ordered_items(self):
        self.items.all().update(ordered=True)
        self.items.clear()
        self.save()
        return self


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    phone_number = models.CharField(max_length=10, blank=True, null=True, default="")
    date_of_birth = models.DateField(default="1900-01-01")
    email_verified = models.BooleanField(default=False)
    email_token = models.UUIDField(default=uuid.uuid4, editable=False)
    default=uuid.uuid4,
    unique=True,
    null=True,
    blank=True,
    editable=False

    def __str__(self):
        return f"Profile {self.user}"
