import json

from rest_framework import status

# API
from rest_framework.response import Response
from rest_framework.decorators import api_view
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.authentication import SessionAuthentication, BasicAuthentication
from rest_framework.permissions import IsAuthenticated
from .permissions import IsSuperuser
from .serializers import *

from django.db.models import Count, Sum
from django.views.generic import DetailView
from vi_address.models import City, District, Ward
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views import View
from datetime import timezone
from django.contrib.auth import logout, authenticate, login
from django.core.paginator import Paginator
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from home.models import *
from django.conf import settings
from datetime import datetime, date, timedelta
from django.utils import timezone as django_timezone
from django.contrib.auth import get_user_model
User = get_user_model()
from home.models import Profile
import qrcode
import hashlib



# VNPAY import
from home.forms import PaymentForm
from .vnpay import vnpay
from datetime import datetime as dt
from django.core.mail import send_mail
import base64
from io import BytesIO


# Google map
import googlemaps
from datetime import datetime
from geopy.geocoders import GoogleV3
from geopy.geocoders import Nominatim

from decouple import config

# GOOGLE_MAPS_API_KEY = config("GOOGLE_MAPS_API_KEY")

# Create your views here.
CITIES = City.objects.all().order_by("name")
DISTRICTS = District.objects.all().order_by("name")
WARDS = Ward.objects.all().order_by("name")


def get_best_selling_item():
    current_date = django_timezone.now()
    seven_days_ago = current_date - timedelta(days=7)

    recent_orders = Payment.objects.filter(
        order_placed_at__range=[seven_days_ago, current_date], paid=True
    )

    item_sales = {}

    for order in recent_orders:
        line_items = order.items.all()
        for line_item in line_items:
            item_id = line_item.item.id
            item_sales[item_id] = item_sales.get(item_id, 0) + line_item.quantity

    if not item_sales:
        return None

    best_selling_item_id = max(item_sales, key=item_sales.get)
    best_selling_item = Item.objects.get(id=best_selling_item_id)
    return best_selling_item

def home(request):
    best_selling_item = get_best_selling_item()

    categories_list = []
    for choice in CATEGORY_CHOICES:
        category = {"key": choice[0], "value": choice[1]}
        categories_list.append(category)

    context = {
        "categories": categories_list,
        "best_selling_item": best_selling_item,
    }

    return render(request, "home/main.html", context)

def menu(request):
    categories_list = []
    for choice in CATEGORY_CHOICES:
        category = {
            "key": choice[0],
            "value": choice[1],
        }
        categories_list.append(category)
    context = {"categories": categories_list}
    return render(request, "home/menu.html", context)


def about(request):
    return render(request, "home/about.html")


def book_table(request):
    return render(request, "home/book-table.html")


# lấy item dựa trên category hoặc query
def get_items(request, category=None, query=None):
    if category:
        items = Item.objects.filter(category=category).order_by("slug")
    elif query:
        items = Item.objects.filter(title__icontains=query)
    else:
        items = Item.objects.all().order_by("slug")

    data = []

    for obj in items:
        item = {
            "title": obj.title,
            "price": obj.price,
            "description": obj.description,
            "image": obj.image.url,
            "slug": obj.slug,
            "category": obj.category,
            "get_absolute_url": obj.get_absolute_url(),
            "get_final_price": obj.get_final_price(),
            "discount": obj.discount,
        }
        data.append(item)

    paginator = Paginator(data, 6)
    page_number = request.GET.get("page")
    page = paginator.get_page(page_number)

    items = list(page)

    return JsonResponse(
        {
            "items": items,
            "has_next": page.has_next(),
            "has_previous": page.has_previous(),
            "page_number": page_number,
            "num_pages": paginator.num_pages,
        }
    )

def send_verify_email(request, user):
    profile = user.profile
    verify_url = request.build_absolute_uri(
        reverse('home:verify-email', args=[profile.email_token])
    )

    send_mail(
        subject='Xác nhận email đăng ký',
        message=f'Vui lòng click link sau để xác nhận tài khoản:\n{verify_url}',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
    )

def verify_email(request, token):
    profile = get_object_or_404(Profile, email_token=token)
    profile.email_verified = True
    profile.save()
    return redirect('home:login')

# lấy item khi vào trang web
def load_items_data_view(request):
    try:
        address_payment_request(request)
        return get_items(request)
    except:
        return get_items(request)


# lấy item khi chọn category
def categories(request):
    category = request.GET.get("category")
    if category == "All":
        category = None
    return get_items(request, category=category)


# lấy item khi search
def search_item(request):
    query = request.GET.get("query")
    return get_items(request, query=query)


# Đăng xuất
def logoutPage(request):
    logout(request)
    return redirect("/")


# Đăng nhập hoặc đăng ký
from django.contrib.auth import authenticate, login
from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth.models import User

def register_login(request):
    page = "login"

    # Nếu đã login thì không cho vào trang login nữa
    if request.user.is_authenticated:
        return redirect("home:home")

    if request.method == "POST":

        # ===================== LOGIN =====================
        if "signin-btn" in request.POST:
            username = request.POST.get("username")
            password = request.POST.get("password")

            user = authenticate(request, username=username, password=password)

            if user is None:
                messages.error(request, "Invalid username or password!")
                return redirect("home:login")

            # 🚫 Chặn login nếu chưa verify email
            if not hasattr(user, "profile") or not user.profile.email_verified:
                messages.error(
                    request,
                    "Please verify your email before logging in."
                )
                return redirect("home:login")

            login(request, user)

            # 🛒 Move guest cart → user cart
            device = request.COOKIES.get("device")
            guest, _ = Guest.objects.get_or_create(device=device)

            guest_cart, _ = Cart.objects.get_or_create(
                guest=guest, ordered=False
            )
            user_cart, _ = Cart.objects.get_or_create(
                user=user, ordered=False
            )

            for item in guest_cart.items.all():
                order_item, created = LineItem.objects.get_or_create(
                    item=item.item,
                    title=item.title,
                    user=user,
                    ordered=False,
                    slug=item.slug,
                    price_each=item.item.get_final_price(),
                    img=item.img,
                )

                if not created:
                    order_item.quantity += item.quantity
                else:
                    order_item.quantity = item.quantity

                order_item.save()
                user_cart.items.add(order_item)

            guest_cart.delete()
            guest.delete()
            user_cart.save()

            return redirect("home:home")

        # ===================== REGISTER =====================
        elif "signup-btn" in request.POST:
            username = request.POST.get("username_signup")
            password = request.POST.get("password_signup")
            email = request.POST.get("email_signup")

            if User.objects.filter(username=username).exists():
                messages.error(request, "Username already exists!")
                return redirect("home:login")

            if User.objects.filter(email=email).exists():
                messages.error(request, "Email already exists!")
                return redirect("home:login")

            user = User.objects.create_user(
                username=username,
                email=email,
                password=password
            )

            # Tạo profile + cart + address
            Profile.objects.get_or_create(user=user)
            Cart.objects.get_or_create(user=user, ordered=False)
            Address.objects.create(user=user, is_default=True)

            # 📧 Gửi email xác minh
            send_verify_email(request, user)

            messages.success(
                request,
                "Registration successful! Please check your email to verify your account."
            )

            return redirect("home:login")

    context = {"page": page}
    return render(request, "home/login.html", context)



def add_to_cart(request):
    if request.user.is_authenticated:
        # Handle user logins but not logged in
        user = get_user(request)

        slug = request.POST.get("slug")
        quantity = request.POST.get("quantity")
        item = get_object_or_404(Item, slug=slug)

        # Create ordering Item
        order_item, created = LineItem.objects.get_or_create(
            item=item,
            title=item.title,
            user=user,
            ordered=False,
            slug=item.slug,
            price_each=item.get_final_price(),
            img=item.image.url,
        )

        # Create and Update cart
        cart_qs = Cart.objects.filter(user=user, ordered=False)
        if cart_qs.exists():
            # Each user has only one cart, so get the first one
            cart = cart_qs.first()

            # Check if the order item is in the cart
            if cart.items.filter(item__slug=item.slug).exists():
                order_item.quantity += int(quantity)
                order_item.save()
            else:
                cart.items.add(order_item)
                order_item.quantity += int(quantity) - int(1)
                order_item.save()
        else:
            ordered_date = django_timezone.now()
            cart = Cart.objects.create(user=request.user)
            cart.items.add(order_item)
            cart.save()

        # Count items in cart
        cart_item_count = cart.items.count()
        return JsonResponse(
            {
                "message": "Thêm sản phầm vào giỏ hàng thành công",
                "cart_item_count": cart_item_count,
            }
        )
    else:
        # return JsonResponse(
        #     {"error": "Vui lòng đăng nhập để thêm sản phẩm!"}, status=403
        # )
        device = request.COOKIES.get("device")
        guest, created = Guest.objects.get_or_create(device=device)

        slug = request.POST.get("slug")
        item = get_object_or_404(Item, slug=slug)

        # Create ordering Item
        order_item, created = LineItem.objects.get_or_create(
            item=item,
            title=item.title,
            guest=guest,
            ordered=False,
            slug=item.slug,
            price_each=item.get_final_price(),
            img=item.image.url,
        )

        # Create and Update cart
        cart_qs = Cart.objects.filter(guest=guest, ordered=False)
        if cart_qs.exists():
            # Each user has only one cart, so get the first one
            print("cart exist")
            cart = cart_qs.last()
            print(cart)

            # Check if the order item is in the cart
            if cart.items.filter(item__slug=item.slug).exists():
                order_item.quantity += 1
                order_item.save()
            else:
                cart.items.add(order_item)
        else:
            ordered_date = django_timezone.now()
            cart = Cart.objects.create(guest=guest)
            cart.items.add(order_item)
            cart.save()

        # Count items in cart
        cart_item_count = cart.items.count()
        return JsonResponse(
            {
                "message": "Thêm sản phầm vào giỏ hàng thành công",
                "cart_item_count": cart_item_count,
            }
        )


def get_user(request):
    try:
        user = request.user
        return user
    except User.DoesNotExist:
        return redirect("home:login")


class summary_cartView(View):
    template = "home/cart_summary.html"
    login_url = "/login/"

    def get(self, *args, **kwargs):
        if self.request.user.is_authenticated:
            address_payment_request(self.request)
            order, created = Cart.objects.get_or_create(user=self.request.user)

            line_items_to_add = LineItem.objects.filter(
                user=self.request.user, ordered=False
            )
            order.items.add(*line_items_to_add)
            optional_addresses = Address.objects.filter(
                user=self.request.user, is_default=False
            )

            default_address, create = Address.objects.get_or_create(
                user=self.request.user, is_default=True
            )
            order.save()

            if default_address.city == "":
                is_blank = True
                context = {
                    "object": order,
                    "optional_addresses": optional_addresses,
                    "cities": CITIES,
                    "districts": DISTRICTS,
                    "wards": WARDS,
                    "is_blank": is_blank,
                }
            else:
                is_blank = False
                city_id = None
                district_id = None

                city_obj = CITIES.filter(name=default_address.city).first()
                if city_obj:
                    city_id = city_obj.id

                district_obj = DISTRICTS.filter(name=default_address.district).first()
                if district_obj:
                    district_id = district_obj.id

                context = {
                    "object": order,
                    "default_address": default_address,
                    "optional_addresses": optional_addresses,
                    "cities": CITIES,
                    "districts": DISTRICTS,
                    "wards": WARDS,
                    "city_id": city_id,
                    "district_id": district_id,
                    "is_blank": is_blank,
                }

            # Return ở cuối nhánh user authenticated
            return render(self.request, self.template, context)

        else:
            device = self.request.COOKIES.get("device")
            guest, created = Guest.objects.get_or_create(device=device)
            order, created = Cart.objects.get_or_create(guest=guest)
            line_items_to_add = LineItem.objects.filter(guest=guest, ordered=False)
            order.items.add(*line_items_to_add)
            order.save()
            is_blank = True
            cart_item_count = order.items.count()
            context = {
                "object": order,
                "cities": CITIES,
                "districts": DISTRICTS,
                "wards": WARDS,
                "is_blank": is_blank,
                "cart_item_count": cart_item_count,
            }

            return render(self.request, self.template, context)


# View bills of user
class billingView(LoginRequiredMixin, View):
    login_url = "/login/"

    def get(self, *args, **kwargs):
        address_payment_request(self.request)
        template = "home/billing.html"
        order, created = Cart.objects.get_or_create(user=self.request.user)
        bill_list = Payment.objects.filter(user=self.request.user)

        # default_address = Address.objects.get(user=self.request.user, is_default=True)
        # optional_addresses = Address.objects.filter(
        #     user=self.request.user, is_default=False
        # )

        context = {
            "object": bill_list,
            # "optional_addresses": optional_addresses,
            # "default_address": default_address,
        }
        # reload order summary
        # reload_order_summary(self.request)

        return render(self.request, template, context)


# Change quantity of item in cart
def update_item(request):
    slug = request.POST.get("slug")
    if request.user.is_authenticated:
        item = get_object_or_404(Item, slug=slug)
        order_item, created = LineItem.objects.get_or_create(
            item=item,
            title=item.title,
            user=request.user,
            ordered=False,
            slug=item.slug,
            price_each=item.get_final_price(),
            img=item.image.url,
        )
        order_qs = Cart.objects.filter(user=request.user, ordered=False)

    else:
        device = request.COOKIES.get("device")
        guest, created = Guest.objects.get_or_create(device=device)
        item = get_object_or_404(Item, slug=slug)
        order_item, created = LineItem.objects.get_or_create(
            item=item,
            title=item.title,
            guest=guest,
            ordered=False,
            slug=item.slug,
            price_each=item.get_final_price(),
            img=item.image.url,
        )
        order_qs = Cart.objects.filter(guest=guest, ordered=False)

    if order_qs.exists():
        order = order_qs[0]
        if request.POST.get("action") == "plus":
            order_item.quantity = order_item.quantity + 1
        else:
            order_item.quantity = order_item.quantity - 1

        order_item.save()

        if order_item.quantity <= 0:
            order_item.delete()
            order.items.remove(order_item)
            order.save()

        cart_sum = int(order.items.count())
        total_price = Cart.get_total(order)
        price = int(order_item.quantity * order_item.item.get_final_price())

        return JsonResponse(
            {
                "quantity": order_item.quantity,
                "id": order_item.item.id,
                "price": price,
                "sum": cart_sum,
                "totalPrice": total_price,
            },
            safe=False,
        )
    else:
        order_item.delete()

    order = order_qs[0]
    price = float(order_item.quantity * order_item.item.price)
    total_price = Cart.get_total(order)

    return JsonResponse(
        {
            "quantity": order_item.quantity,
            "id": order_item.item.id,
            "price": price,
            "totalPrice": total_price,
        },
        safe=False,
    )


# Xóa khỏi giỏ hàng
def remove_from_cart(request):
    slug = request.POST.get("slug")
    if request.user.is_authenticated:
        item = get_object_or_404(Item, slug=slug)
        order_qs = Cart.objects.filter(user=request.user, ordered=False)
        order_item, created = LineItem.objects.get_or_create(
            item=item,
            title=item.title,
            user=request.user,
            ordered=False,
            slug=item.slug,
            price_each=item.get_final_price(),
            img=item.image.url,
        )
    else:
        # Handle guest
        device = request.COOKIES.get("device")
        guest, created = Guest.objects.get_or_create(device=device)
        item = get_object_or_404(Item, slug=slug)
        order_qs = Cart.objects.filter(guest=guest, ordered=False)
        order_item, created = LineItem.objects.get_or_create(
            item=item,
            title=item.title,
            guest=guest,
            ordered=False,
            slug=item.slug,
            price_each=item.get_final_price(),
            img=item.image.url,
        )

    order_item.quantity = 0
    order_item.save()
    order_item.delete()

    if order_qs.exists():
        order = order_qs[0]
        total_price = 0
        if order.items.filter(item__slug=item.slug).exists():
            order.items.remove(order_item)
            order.save()
        cart_sum = order.items.count()

        total_price = Cart.get_total(order)

        return JsonResponse(
            {
                "message": "Item removed from cart successfully",
                "id": item.id,
                "slug": slug,
                "quantity": order_item.quantity,
                "sum": cart_sum,
                "totalPrice": total_price,
            },
            safe=False,
        )
    return JsonResponse({"message": "something wrong if go here"}, safe=False)


# Bill checkout
class checkout_bill(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        if self.request.method == "POST":
            if self.request.user.is_authenticated:
                user = self.request.user
                cart_qs = Cart.objects.filter(user=user, ordered=False)

                try:
                    # Get address before checkout
                    address = Address.objects.get(user=user, is_default=True)
                    payment_id = self.request.POST.get("order_item_id")
                    payment = Payment.objects.get(user=user, id=payment_id)

                    # order.items.add(*payment.items.all())
                    for item in payment.items.all():
                        # Create ordering Item like adding to cart
                        order_item, created = LineItem.objects.get_or_create(
                            item=item.item,
                            title=item.title,
                            user=user,
                            ordered=False,
                            slug=item.slug,
                            price_each=item.item.get_final_price(),
                            img=item.img,
                        )

                        # Create and Update cart
                        if cart_qs.exists:
                            # Each user has only one cart, so get the first one
                            cart = cart_qs.first()

                            # Check if the order item is in the cart
                            if cart.items.filter(item__slug=item.slug).exists():
                                order_item.quantity += item.quantity
                                order_item.save()
                            else:
                                order_item.quantity = item.quantity
                                order_item.save()
                                cart.items.add(order_item)
                        else:
                            ordered_date = django_timezone.now()
                            cart = Cart.objects.create(
                                user=request.user, ordered_date=ordered_date
                            )
                            order_item.quantity = item.quantity
                            order_item.save()
                            cart.items.add(order_item)
                            cart.save()

                    # Delete payment after click pay
                    payment.delete()

                    # Redirect to cart summary
                    cart_url = reverse("home:cart-summary")
                    return redirect(cart_url)
                except Address.DoesNotExist:
                    return redirect("home:user_profile")
            else:
                return redirect("home:login")

        else:
            return HttpResponse("Invalid request method")


# Original checkout
class checkout(LoginRequiredMixin, View):
    login_url = "/login/"

    def post(self, request, *args, **kwargs):
        print("Checkout POST called")
        if not request.user.is_authenticated:
            print("User not authenticated")
            return redirect("home:login")
        if request.method == "POST":
            address = request.POST.get("address")
            ward = request.POST.get("ward")
            district = request.POST.get("district")
            city = request.POST.get("city")
            print(f"Address data: address='{address}', ward='{ward}', district='{district}', city='{city}'")
            if not all([address, ward, district, city]):
                print("Address data incomplete")
                return HttpResponse("Địa chỉ không đầy đủ. Vui lòng nhập đầy đủ địa chỉ.")

            try:
                cart_instance = Cart.objects.get(user=request.user)
                cart_instance.temp_address = f"{address}, {ward}, {district}, {city}"
                cart_instance.save()
                print("Cart updated")

                # Order handle
                order, created = Cart.objects.get_or_create(user=self.request.user)
                line_items_to_add = LineItem.objects.filter(
                    user=self.request.user, ordered=False
                )
                order.items.add(*line_items_to_add)
                print(f"Order items added: {order.items.count()}")

                default_address = Address.objects.get(
                    user=self.request.user, is_default=True
                )
                optional_addresses = Address.objects.filter(
                    user=self.request.user, is_default=False
                )
                print(f"Addresses: default={default_address}, optional={optional_addresses.count()}")

                # # Google maps

                print(f"Using Geocoding API Key: {settings.GOOGLE_GEOCODING_API_KEY[:10]}...")
                print(f"Using Distance API Key: {settings.GOOGLE_DISTANCE_API_KEY[:10]}...")
                gmaps = googlemaps.Client(key=settings.GOOGLE_DISTANCE_API_KEY)
                from_address = (
                    "Hàn Thuyên, khu phố 6 P, Thủ Đức, Thành phố Hồ Chí Minh, Vietnam"
                )
                to_address = f"{address}, {ward}, {district}, {city}"
                print(f"From: {from_address}")
                print(f"To: {to_address}")
                now = datetime.now()

                # Use geopy to get latitude and longitude
                try:
                    geolocator = GoogleV3(api_key=settings.GOOGLE_GEOCODING_API_KEY)
                    to_address_coordinates = geolocator.geocode(to_address)
                    print(f"Geocoding result: {to_address_coordinates}")
                    if to_address_coordinates:
                        des_lat = to_address_coordinates.latitude
                        des_lng = to_address_coordinates.longitude
                        print(f"Coords: {des_lat}, {des_lng}")
                    else:
                        des_lat = None
                        des_lng = None
                except Exception as e:
                    print(f"Geocoding error: {e}")
                    des_lat = None
                    des_lng = None

                # # Calculate distance and time (commented out, using fixed values)
                # try:
                #     calculate = gmaps.distance_matrix(
                #         from_address, to_address, mode="driving", departure_time=now
                #     )
                #     print(f"Distance matrix result: {calculate}")
                #     if calculate['status'] == 'OK' and calculate["rows"][0]["elements"][0]["status"] == 'OK':
                #         distance_text = calculate["rows"][0]["elements"][0]["distance"]["text"]
                #         duration_text = calculate["rows"][0]["elements"][0]["duration"]["text"]
                #         delivery_info = f'Khoảng {distance_text} - Thời gian giao hàng ước tính {duration_text}'
                #         print(f"Delivery info: {delivery_info}")
                #     else:
                #         delivery_info = "Không thể tính khoảng cách. Vui lòng kiểm tra địa chỉ."
                #         print(f"Distance matrix status: {calculate['status']}")
                # except Exception as e:
                #     print(f"Distance matrix error: {e}")
                #     # Fallback based on city
                #     if "ho chi minh" in city.lower() or "tp.hcm" in city.lower() or "hồ chí minh" in city.lower():
                #         distance_km = 10
                #         duration_minutes = 30
                #     else:
                #         distance_km = 100
                #         duration_minutes = 120
                #     delivery_info = f"Khoảng {distance_km} km - Thời gian giao hàng ước tính {duration_minutes} phút"
                #     print(f"Fallback delivery info: {delivery_info}")

                # Fixed delivery info based on city
                if "ho chi minh" in city.lower() or "tp.hcm" in city.lower() or "hồ chí minh" in city.lower():
                    distance_km = 10
                    duration_minutes = 30
                else:
                    distance_km = 100
                    duration_minutes = 120
                delivery_info = f"Khoảng {distance_km} km - Thời gian giao hàng ước tính {duration_minutes} phút"

                # Calculate shipping fee based on city
                if "ho chi minh" in city.lower() or "tp.hcm" in city.lower() or "hồ chí minh" in city.lower():
                    shipping_fee = 20000
                else:
                    shipping_fee = 60000

                total_with_shipping = order.get_total() + shipping_fee

                context = {
                    "object": order,
                    "optional_addresses": optional_addresses,
                    "default_address": default_address,
                    "delivery_info": delivery_info,
                    "des_coordinates_lat": des_lat,
                    "des_coordinates_lng": des_lng,
                    "shipping_fee": shipping_fee,
                    "total_with_shipping": total_with_shipping,
                }

                template = "home/checkout.html"
                print("Rendering checkout template")
                return render(request, template, context)
            except Cart.DoesNotExist:
                print("Cart does not exist")
                return HttpResponse("Cart instance not found.")
            except Address.DoesNotExist:
                print("Default address does not exist")
                # Use empty address
                default_address = None
                optional_addresses = Address.objects.filter(
                    user=self.request.user, is_default=False
                )
                # Set default delivery_info
                delivery_info = "Địa chỉ mặc định chưa có. Vui lòng cập nhật."
                des_lat = None
                des_lng = None
                shipping_fee = 0  # Default when no address
                total_with_shipping = order.get_total() + shipping_fee
                context = {
                    "object": order,
                    "optional_addresses": optional_addresses,
                    "default_address": default_address,
                    "delivery_info": delivery_info,
                    "des_coordinates_lat": des_lat,
                    "des_coordinates_lng": des_lng,
                    "shipping_fee": shipping_fee,
                    "total_with_shipping": total_with_shipping,
                }
                return render(request, "home/checkout.html", context)
            except Exception as e:
                print(f"Checkout error: {e}")
                return HttpResponse(f"Error: {e}")
        else:
            print("Not POST")
            return HttpResponse("Invalid request method")


# Get payment information
def get_payment_info(request):
    order_id = request.POST.get("data_id")
    if request.user.is_authenticated:
        try:
            # Try to get payment object
            payment = Payment.objects.get(user=request.user, id=order_id)

            # Get payment info
            id = payment.id
            total_price = int(payment.total)
            items = list(payment.items.values())
            order_status = payment.status

            # Return data
            return JsonResponse(
                {
                    "id": id,
                    "total_price": total_price,
                    "items": items,
                    "status": order_status,
                },
                safe=False,
            )
        except Payment.DoesNotExist:
            return JsonResponse({"error": "Payment does not exist"}, status=404)
    else:
        return JsonResponse({"error": "User is not authenticated"}, status=403)


def alter_payment(request):
    if request.user.is_authenticated:
        try:
            data = json.loads(request.POST.get("data"))

            # Get id and action
            id = data.get("id")
            action = data.get("action")
            group = data.get("group")
            payment = get_object_or_404(Payment, user=request.user, id=id, paid=False)

            if action == "cancel":
                payment.delete()
                print("cancel")
                return JsonResponse(
                    {"id": id, "action": "cancel", "message": "Payment canceled"},
                    safe=False,
                )

            if action == "confirm":
                print("confirm")

            if group == "edit":
                item_id = data.get("item_id")
                if action == "delete-item":
                    blank = False
                    payment.items.remove(item_id)
                    total = payment.get_total_final_price()
                    payment.total = total
                    payment.save()
                    if total == 0:
                        blank = True
                        payment.delete()
                    print(total)
                    return JsonResponse(
                        {
                            "id": id,
                            "item_id": item_id,
                            "total": total,
                            "is_blank": blank,
                            "action": "delete-item",
                            "message": "Delete item successfully",
                        },
                        safe=False,
                    )
                if action == "plus" and not payment.paid:
                    item = LineItem.objects.get(user=request.user, id=item_id)
                    item.quantity = item.quantity + 1
                    item.save()
                    total = payment.get_total_final_price()
                    payment.total = total

                    payment.save()

                    print(total)
                    return JsonResponse(
                        {
                            "id": id,
                            "item_id": item_id,
                            "total": total,
                            "quantity": item.quantity,
                            "action": "plus",
                            "message": "Plus item successfully",
                        },
                        safe=False,
                    )
                if action == "minus" and not payment.paid:
                    blank = False
                    item = LineItem.objects.get(user=request.user, id=item_id)

                    item.quantity = item.quantity - 1
                    item.save()

                    if item.quantity == 0:
                        item.delete()
                        payment.items.remove(item_id)
                        payment.save()

                    total = payment.get_total_final_price()
                    payment.total = total

                    payment.save()

                    if total == 0:
                        payment.delete()
                        blank = True
                    return JsonResponse(
                        {
                            "id": id,
                            "item_id": item_id,
                            "total": total,
                            "is_blank": blank,
                            "quantity": item.quantity,
                            "action": "minus",
                            "message": "Minus item successfully",
                        },
                        safe=False,
                    )
         

            # Return data
            return JsonResponse({"message": "Success"}, safe=False)
        except Payment.DoesNotExist:
            return JsonResponse({"error": "Payment does not exist"}, status=404)

    else:
        return JsonResponse({"error": "User is not authenticated"}, status=403)


# Lấy hồ sơ người dùng
def get_profile_user(request):
    user = request.user

    profile, created = Profile.objects.get_or_create(user=user)

    date_of_birth = profile.date_of_birth
    formatted_date = date_of_birth.strftime("%Y-%m-%d")

    optional_addresses = Address.objects.filter(
        user=user, is_default=False
    )

    default_address, created = Address.objects.get_or_create(
        user=user, is_default=True
    )

    if not default_address.city:
        is_blank = True
        context = {
            "optional_addresses": optional_addresses,
            "user": user,
            "date_of_birth": formatted_date,
            "cities": CITIES,
            "districts": DISTRICTS,
            "wards": WARDS,
            "is_blank": is_blank,
        }
    else:
        is_blank = False
        city = CITIES.filter(name=default_address.city).first()
        district = DISTRICTS.filter(name=default_address.district).first()

        context = {
            "default_address": default_address,
            "optional_addresses": optional_addresses,
            "user": user,
            "date_of_birth": formatted_date,
            "cities": CITIES,
            "districts": DISTRICTS,
            "wards": WARDS,
            "city_id": city.id if city else None,
            "district_id": district.id if district else None,
            "is_blank": is_blank,
        }

    return render(request, "home/profile_user.html", context)


# Đổi mật khẩu
def change_password(request):
    if request.method == "POST":
        current_password = request.POST.get("current_password")
        new_password = request.POST.get("new_password")
        confirm_new_password = request.POST.get("confirm_new_password")

        user = request.user

        if user.check_password(current_password):
            if new_password == confirm_new_password:
                user.set_password(new_password)
                user.save()
                login(
                    request, user, backend="django.contrib.auth.backends.ModelBackend"
                )
                return JsonResponse({"success": "Thay đổi mật khẩu thành công"})
        else:
            return JsonResponse({"error": "Mật khẩu cũ không đúng"})


# Lấy địa chỉ mặc định của user
def get_default_address(request):
    if request.user.is_authenticated:
        try:
            address = Address.objects.get(user=request.user, is_default=True)
            return JsonResponse(
                {
                    "street": address.street,
                    "ward": address.ward,
                    "district": address.district,
                    "city": address.city,
                },
                safe=False,
            )
        except Address.DoesNotExist:
            return JsonResponse(
                {
                    "message": "User do not have a default address",
                },
                safe=False,
            )
    else:
        return JsonResponse(
            {
                "message": "User is not authenticated",
            },
            safe=False,
        )


# Thay đổi địa chỉ mặc định
def change_default_address(request):
    if request.method == "POST":
        user = request.user
        street = request.POST.get("street")
        ward = request.POST.get("ward")
        district = request.POST.get("district")
        city = request.POST.get("city")

        default_address = Address.objects.get(user=user, is_default=True)
        default_address.street = street
        default_address.ward = ward
        default_address.district = district
        default_address.city = city
        default_address.save()
    return JsonResponse({"message": "changed default address"})


# Thay đổi hồ sơ người dùng
def change_profile_user(request):
    if request.method == "POST":
        current_user = request.user
        current_username = request.user.username

        first_name = request.POST.get("first_name")
        last_name = request.POST.get("last_name")
        email = request.POST.get("email")
        phone_number = request.POST.get("phone_number")
        date_of_birth = request.POST.get("date_of_birth")

        user = User.objects.get(username=current_username)
        user.first_name = first_name
        user.last_name = last_name
        user.email = email
        user.userprofile.phone_number = phone_number
        user.userprofile.date_of_birth = date_of_birth
        user.save()
        user.userprofile.save()

        street = request.POST.get("street")
        ward = request.POST.get("ward")
        district = request.POST.get("district")
        city = request.POST.get("city")
        action = request.POST.get("action")
        optional_id = request.POST.get("optional_id")

        optional_addresses = Address.objects.filter(is_default=False, user=request.user)
        if action == "default":
            default_address = Address.objects.get(is_default=True, user=current_user)
            default_address.street = street
            default_address.ward = ward
            default_address.district = district
            default_address.city = city
            default_address.save()
        elif action == "optional":
            optional_address = Address.objects.get(
                is_default=False, user=current_user, id=optional_id
            )
            optional_address.street = street
            optional_address.ward = ward
            optional_address.district = district
            optional_address.city = city
            optional_address.save()
        else:
            if optional_addresses.count() >= 2:
                return JsonResponse({"error": "Tối đa 2 địa chỉ tùy chọn!"}, status=403)
            else:
                new_optional_address = Address(
                    user=current_user,
                    street=street,
                    ward=ward,
                    district=district,
                    city=city,
                    is_default=False,
                )
                new_optional_address.save()
        optional_data = []
        for optional_address in optional_addresses:
            optional_address = {
                "street": optional_address.street,
                "ward": optional_address.ward,
                "district": optional_address.district,
                "city": optional_address.city,
                "id": optional_address.id,
            }
            optional_data.append(optional_address)

        default_address = Address.objects.get(is_default=True, user=request.user)
        default_data = []
        data = {
            "street": default_address.street,
            "ward": default_address.ward,
            "district": default_address.district,
            "city": default_address.city,
            "id": default_address.id,
        }
        default_data.append(data)
        return JsonResponse(
            {
                "message": "changed profile",
                "optional_data": optional_data,
                "default_data": default_data,
            }
        )


# Xóa địa chỉ tùy chọn
def delete_optional_address(request):
    if request.method == "POST":
        current_user = request.user
        optional_id = request.POST.get("optional_id")
        optional_address = Address.objects.get(
            is_default=False, user=current_user, id=optional_id
        )
        optional_address.delete()

    optional_addresses = Address.objects.filter(is_default=False, user=request.user)
    data = []
    for optional_address in optional_addresses:
        optional_address = {
            "street": optional_address.street,
            "ward": optional_address.ward,
            "district": optional_address.district,
            "city": optional_address.city,
            "id": optional_address.id,
        }
        data.append(optional_address)
    return JsonResponse({"message": "changed profile", "data": data})


def get_districts(request):
    city_id = request.GET.get("city_id")
    if city_id:
        districts = District.objects.filter(parent_code_id=city_id)
        items = [
            {
                "id": d.id,
                "code": d.code,
                "name": d.name,
                "slug": d.slug,
                "type": d.type,
                "name_with_type": d.name_with_type,
                "path": d.path,
                "path_with_type": d.path_with_type,
                "parent_code_id": d.parent_code_id,
            }
            for d in districts
        ]
        return JsonResponse({"items": items})
    else:
        return JsonResponse({"error": "Invalid city_id"})


def get_wards(request):
    district_id = request.GET.get("district_id")
    if district_id:
        wards = Ward.objects.filter(parent_code_id=district_id)
        items = [
            {
                "id": w.id,
                "code": w.code,
                "name": w.name,
                "slug": w.slug,
                "type": w.type,
                "name_with_type": w.name_with_type,
                "path": w.path,
                "path_with_type": w.path_with_type,
                "parent_code_id": w.parent_code_id,
            }
            for w in wards
        ]
        return JsonResponse({"items": items})
    else:
        return JsonResponse({"error": "Invalid district_id"})

def get_location_infor(location_id):
    districts = DISTRICTS.filter(parent_code_id=location_id)
    items = []
    for district in districts:
        item = {
            "name": district.name,
            "id": district.id,
            "code": district.code,
            "name_with_type": district.name_with_type,
            "parent_code_id": district.parent_code_id,
        }
        items.append(item)
    return JsonResponse({"items": items})


# VNPay
# email towh.th182@gmail.com
# pass Ajax123@123

# Payment function


# Payment URL
def payment(request):
    if request.method != "POST":
        return render(request, "base.html", {"title": "Thanh toán"})

    form = PaymentForm(request.POST)
    if not form.is_valid():
        return render(request, "home/cart_summary.html", {"title": "Thanh toán"})

    # ===============================
    # 1. Lấy dữ liệu form
    # ===============================
    order_type = "other"
    order_id = form.cleaned_data["order_id"]
    amount = form.cleaned_data["amount"]
    order_desc = form.cleaned_data["order_desc"]
    language = form.cleaned_data.get("language", "vn")
    bank_code = ""

    # ===============================
    # 2. Lấy user / cart / address
    # ===============================
    user = request.user
    try:
        cart = Cart.objects.get(user=user)
    except Cart.DoesNotExist:
        return redirect("home:home")

    if cart.items.count() == 0:
        return redirect("home:home")

    if cart.temp_address != "None, None, None, None":
        address = cart.temp_address
    else:
        try:
            address = Address.objects.get(user=user, is_default=True)
        except Address.DoesNotExist:
            return redirect("home:user_profile")

    # ===============================
    # 3. TẠO ORDER (KHÔNG total)
    # ===============================
    placed_order = Order.objects.create(
        user=user,
        address=str(address),
    )

    placed_order.items.set(
        LineItem.objects.filter(user=user, ordered=False)
    )

    # ===============================
    # 4. TẠO PAYMENT (CÓ total)
    # ===============================
    payment = placed_order.create_payment()
    # ===============================
    # 5. Build URL VNPAY
    # ===============================
    vnp = vnpay()
    vnp.requestData["vnp_Version"] = "2.1.0"
    vnp.requestData["vnp_Command"] = "pay"
    vnp.requestData["vnp_TmnCode"] = settings.VNPAY_TMN_CODE
    vnp.requestData["vnp_Amount"] = int(payment.total * 100)
    vnp.requestData["vnp_CurrCode"] = "VND"
    vnp.requestData["vnp_TxnRef"] = order_id
    vnp.requestData["vnp_OrderInfo"] = order_desc
    vnp.requestData["vnp_OrderType"] = order_type
    vnp.requestData["vnp_Locale"] = language or "vn"
    vnp.requestData["vnp_CreateDate"] = dt.now().strftime("%Y%m%d%H%M%S")
    vnp.requestData["vnp_ReturnUrl"] = settings.VNPAY_RETURN_URL

    if bank_code:
        vnp.requestData["vnp_BankCode"] = bank_code

    vnpay_payment_url = vnp.get_payment_url(
        settings.VNPAY_PAYMENT_URL,
        settings.VNPAY_HASH_SECRET_KEY
    )

    # ===============================
    # 6. Render trang chọn phương thức thanh toán
    # ===============================
    return render(
        request,
        "home/cart_summary.html",
        {
            "object": cart,
            "show_payment_options": True,
            "payment_url": vnpay_payment_url,
            "order": placed_order,
            "payment": payment,
            "order_id": placed_order.id,       
            "amount": payment.total,             
            "order_desc": f"Order #{placed_order.id}", 
        },
    )

# IPN URL
def payment_ipn(request):
    inputData = request.GET
    if inputData:
        vnp = vnpay()
        vnp.responseData = inputData.dict()
        order_id = inputData["vnp_TxnRef"]
        amount = inputData["vnp_Amount"]
        order_desc = inputData["vnp_OrderInfo"]
        vnp_TransactionNo = inputData["vnp_TransactionNo"]
        vnp_ResponseCode = inputData["vnp_ResponseCode"]
        vnp_TmnCode = inputData["vnp_TmnCode"]
        vnp_PayDate = inputData["vnp_PayDate"]
        vnp_BankCode = inputData["vnp_BankCode"]
        vnp_CardType = inputData["vnp_CardType"]
        
        if vnp.validate_response(settings.VNPAY_HASH_SECRET_KEY):
            firstTimeUpdate = True
            totalAmount = True
            user = request.user

            if totalAmount:
                if firstTimeUpdate:
                    if vnp_ResponseCode == "00":
                        try:
                            # Lấy placed_order
                            placed_order = Order.objects.filter(
                                user=request.user,
                                status="placed",
                            ).order_by('-placed_order_at').first()
                            
                            if not placed_order:
                                raise Order.DoesNotExist("No placed order found")
                            
                            placed_order.status = "confirmed"
                            placed_order.save()

                            # Mark items as ordered
                            for item in placed_order.items.all():
                                item.ordered = True
                                item.save()

                            # Lấy payment từ database - CHỖ NÀY QUAN TRỌNG
                            payment = Payment.objects.get(order_id=placed_order)
                            payment.confirm_payment()
                            payment.save()

                            # Xóa cart
                            cart = Cart.objects.get(user=request.user)
                            cart.wipe_ordered_items()
                            cart.save()

                            # Send email
                            subject = f'Đơn hàng {order_id} thanh toán thành công'
                            message = f'Chào {user.username},\n\nĐơn hàng {order_id} của bạn đã được thanh toán thành công.\nSố tiền: {amount} VND\nMô tả: {order_desc}\n\nCảm ơn bạn đã mua hàng!'
                            from_email = settings.EMAIL_HOST_USER if hasattr(settings, 'EMAIL_HOST_USER') and settings.EMAIL_HOST_USER else 'noreply@example.com'
                            recipient_list = [user.email]
                            
                            try:
                                send_mail(subject, message, from_email, recipient_list)
                                print("Email sent successfully")
                            except Exception as email_error:
                                print(f"Email send error: {email_error}")

                            print("Payment Successfully")
                            
                        except Order.DoesNotExist:
                            print("PlacedOrder not found")
                            result = JsonResponse({"RspCode": "01", "Message": "Order not found"})
                            return result
                        except Payment.DoesNotExist:
                            print("Payment not found")
                            result = JsonResponse({"RspCode": "01", "Message": "Payment not found"})
                            return result
                        except Exception as e:
                            print(f"Payment update error: {e}")
                            result = JsonResponse({"RspCode": "99", "Message": "Update error"})
                            return result

                    else:
                        address_payment_request(request)
                        print("Payment Error.")
                    
                    result = JsonResponse({"RspCode": "00", "Message": "Confirm Success"})
                    return result
                else:
                    result = JsonResponse({"RspCode": "02", "Message": "Order Already Update"})
            else:
                result = JsonResponse({"RspCode": "04", "Message": "invalid amount"})
        else:
            result = JsonResponse({"RspCode": "97", "Message": "Invalid Signature"})
    else:
        result = JsonResponse({"RspCode": "99", "Message": "Invalid request"})

    address_payment_request(request)
    return result


# ReturnURL
def payment_return(request):
    inputData = request.GET
    if inputData:
        vnp = vnpay()
        vnp.responseData = inputData.dict()
        order_id = inputData["vnp_TxnRef"]
        amount = int(inputData["vnp_Amount"]) / 100
        order_desc = inputData["vnp_OrderInfo"]
        vnp_TransactionNo = inputData["vnp_TransactionNo"]
        vnp_ResponseCode = inputData["vnp_ResponseCode"]
        vnp_TmnCode = inputData["vnp_TmnCode"]
        vnp_PayDate = inputData["vnp_PayDate"]
        vnp_BankCode = inputData["vnp_BankCode"]
        vnp_CardType = inputData["vnp_CardType"]
        if vnp.validate_response(settings.VNPAY_HASH_SECRET_KEY):
            if vnp_ResponseCode == "00":
                payment_ipn(request)
                return render(
                    request,
                    "home/payment_return.html",
                    {
                        "title": "Payment Result",
                        "result": "Successful",
                        "order_id": order_id,
                        "amount": amount,
                        "order_desc": order_desc,
                        "vnp_TransactionNo": vnp_TransactionNo,
                        "vnp_ResponseCode": vnp_ResponseCode,
                    },
                )
            else:
                payment_ipn(request)
                return render(
                    request,
                    "home/payment_return.html",
                    {
                        "title": "Payment Result",
                        "result": "Fail",
                        "order_id": order_id,
                        "amount": amount,
                        "order_desc": order_desc,
                        "vnp_TransactionNo": vnp_TransactionNo,
                        "vnp_ResponseCode": vnp_ResponseCode,
                    },
                )
        else:
            payment_ipn(request)
            return render(
                request,
                "home/payment_return.html",
                {
                    "title": "Payment Result",
                    "result": "Fail",
                    "order_id": order_id,
                    "amount": amount,
                    "order_desc": order_desc,
                    "vnp_TransactionNo": vnp_TransactionNo,
                    "vnp_ResponseCode": vnp_ResponseCode,
                    "msg": "Sai checksum",
                },
            )
    else:
        payment_ipn(request)
        return render(
            request,
            "home/payment_return.html",
            {"title": "Payment Result", "result": ""},
        )


# Payment cash method
def payment_cash(request):
    if not request.user.is_authenticated:
        return redirect("home:login")

    # CHẤP NHẬN CẢ GET VÀ POST
    if request.method == "GET":
        order_id = request.GET.get("order_id")
    else:
        order_id = request.POST.get("order_id")
    
    order_desc = request.POST.get("order_desc", "") or request.GET.get("order_desc", "")
    user = request.user

    try:
        # 1. Tìm order theo ID cụ thể
        if order_id:
            placed_order = Order.objects.get(id=order_id, user=user)
        else:
            # Fallback: lấy order mới nhất
            placed_order = Order.objects.filter(
                user=user,
                status="placed",
            ).order_by("-placed_order_at").first()

        if not placed_order:
            raise Order.DoesNotExist("No placed order found")

        # 2. Lấy hoặc tạo payment
        try:
            payment = placed_order.payment  # Nếu đã có payment
        except:
            payment = placed_order.create_payment()  # ← SỬA Ở ĐÂY
        
        payment.confirm_payment()
        payment.save()

        # 3. Cập nhật order
        placed_order.status = "confirmed"
        placed_order.save()

        # 4. Lấy amount TỪ DB (KHÔNG từ POST)
        amount = payment.total

        # 5. Wipe cart
        cart = Cart.objects.get(user=user)
        cart.wipe_ordered_items()
        cart.save()

        # 6. Gửi email
        subject = f"Đơn hàng {order_id} thanh toán thành công"
        message = (
            f"Chào {user.username},\n\n"
            f"Đơn hàng {order_id} của bạn đã được thanh toán thành công bằng tiền mặt.\n"
            f"Số tiền: {amount} VND\n"
            f"Mô tả: {order_desc}\n\n"
            f"Cảm ơn bạn đã mua hàng!"
        )
        from_email = (
            settings.EMAIL_HOST_USER
            if getattr(settings, "EMAIL_HOST_USER", None)
            else "noreply@example.com"
        )

        if user.email:
            send_mail(subject, message, from_email, [user.email])

        return render(
            request,
            "home/payment_return.html",
            {
                "title": "Payment Result",
                "result": "Successful",
                "order_id": order_id,
                "amount": amount,
                "order_desc": order_desc,
                "vnp_TransactionNo": "N/A",
                "vnp_ResponseCode": "00",
            },
        )

    except Exception as e:
        return render(
            request,
            "home/payment_return.html",
            {
                "title": "Payment Result",
                "result": "Fail",
                "order_id": order_id,
                "amount": 0,
                "order_desc": order_desc,
                "vnp_TransactionNo": "N/A",
                "vnp_ResponseCode": "01",
                "msg": str(e),
            },
        )
# Payment bank method (sepay)
def payment_bank(request):
    if not request.user.is_authenticated:
        return redirect("home:login")

    if request.method == "POST":
        order_id = request.POST.get("order_id")
        amount_str = request.POST.get("amount", "")
        
        try:
            amount = int(amount_str)
            if amount <= 0:
                return JsonResponse({
                    "error": "Số tiền không hợp lệ"
                }, status=400)
        except (ValueError, TypeError):
            return JsonResponse({
                "error": "Số tiền không hợp lệ"
            }, status=400)

        if not order_id:
            return JsonResponse({
                "error": "Không tìm thấy đơn hàng"
            }, status=400)

        content = f"SEPAY {order_id}"

        Order.objects.filter(
            id=order_id,
            user=request.user
        ).update(status="pending")

        vietqr_payload = generate_vietqr_payload(
            bank_bin=settings.SEPAY_BANK_BIN,
            account_number=settings.SEPAY_ACCOUNT_NUMBER,
            account_name=settings.SEPAY_ACCOUNT_NAME,
            amount=amount,
            description=content
        )

        qr = qrcode.make(vietqr_payload)
        buffer = BytesIO()
        qr.save(buffer, format="PNG")
        qr_base64 = base64.b64encode(buffer.getvalue()).decode('utf-8')  # Thêm 'utf-8'

        return JsonResponse({
            "bank_name": settings.SEPAY_BANK_NAME,
            "account_number": settings.SEPAY_ACCOUNT_NUMBER,
            "account_name": settings.SEPAY_ACCOUNT_NAME,
            "amount": amount,
            "content": content,
            "qr_code": f"data:image/png;base64,{qr_base64}"
        }, json_dumps_params={'ensure_ascii': False})  # Thêm này để xử lý tiếng Việt

    return redirect("home:cart-summary")

def generate_vietqr_payload(
    bank_bin,
    account_number,
    account_name,
    amount,
    description
    ):
    def tlv(tag, value):
        return f"{tag}{len(value):02d}{value}"

    payload = "000201010212"

    # Bank info (NAPAS)
    payload += "38"
    payload += tlv(
        "01",
        f"0010A00000072701{tlv('00', bank_bin)}{tlv('01', account_number)}"
    )

    payload += tlv("52", "0000")
    payload += tlv("53", "704")  # VND
    payload += tlv("54", str(amount))
    payload += tlv("58", "VN")
    payload += tlv("59", account_name)

    # Additional data (Nội dung chuyển khoản)
    payload += "62" + tlv("08", description)

    payload += "6304"  # CRC placeholder
    return payload

# def get_client_ip(request):
#    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
#    if x_forwarded_for:
#        ip = x_forwarded_for.split(",")[0]
#    else:
#        ip = request.META.get("REMOTE_ADDR")
#    return ip


# reload order summary to prevent duplicate create placed_order with status 'waiting'
def reload_order_summary(request):
    user = request.user
    try:
        address_payment_request(request)

    except Order.DoesNotExist:
        print("no order waiting")
        pass


# address payment request
def address_payment_request(request):
    # placed_order model
    placed_orders = Order.objects.filter(user=request.user, status="waiting")

    for placed_order in placed_orders:
        placed_order.status = "pending"
        placed_order.save()

    # payment model
    for placed_order in placed_orders:
        payment = placed_order.placed_order()
        payment.save()

    # delete placed_order
    for placed_order in placed_orders:
        placed_order.delete()

    # bill model
    bills = Order.objects.filter(user=request.user, status="temp")

    # delete placed_order
    for bill in bills:
        bills.delete()

    # delete zero cost payment
    payments = Payment.objects.filter(user=request.user, total=0)
    for payment in payments:
        payment.delete()


######## END PAYMENT ########


def sort_cart(request):
    if request.method == "GET":
        sort = request.GET.get("sort")

        # Sort list cart
        cart = Cart.objects.get(user=request.user)
        items = cart.items.filter(user=request.user, ordered=False)
        sorted_items = sorted(items, key=lambda x: x.get_final_price())

        for item in sorted_items:
            print(item.get_final_price())

        # Apply sort condition
        if sort == "true":  # ascending
            cart.items.clear()
            for item in sorted_items:
                cart.items.add(item)
        else:  # descending
            cart.items.clear()
            for item in reversed(sorted_items):
                cart.items.add(item)

        for item in cart.items.all():
            print(item.get_final_price())

        cart.save()
        print("ok")
    return JsonResponse({"message": "sorted cart"})

def sepay_webhook(request):
    # 1️⃣ Check API Key header
    auth = request.headers.get("Authorization")

    expected = f"Apikey {settings.SEPAY_API_KEY}"

    if auth != expected:
        return JsonResponse(
            {"message": "Unauthorized"},
            status=401
        )

    # 2️⃣ Only accept POST
    if request.method != "POST":
        return JsonResponse(
            {"message": "Method not allowed"},
            status=405
        )

    data = json.loads(request.body)

    # 3️⃣ Check payment success
    if data.get("status") != "success":
        return JsonResponse({"message": "Ignored"}, status=200)

    # 4️⃣ Parse order_id
    content = data.get("content", "")
    if not content.startswith("SEPAY "):
        return JsonResponse({"message": "Invalid content"}, status=400)

    order_id = content.replace("SEPAY ", "").strip()

    # 5️⃣ Update order
    try:
        order = Order.objects.get(id=order_id, status="pending")
        order.status = "paid"
        order.save()

        Payment.objects.create(
            user=order.user,
            order=order,
            total=data["amount"],
            transaction_id=data["transaction_id"],
            method="bank"
        )

    except Order.DoesNotExist:
        return JsonResponse(
            {"message": "Order not found"},
            status=404
        )

    return JsonResponse({"message": "OK"})

class ItemDetailView(DetailView):
    model = Item
    template_name = "home/detail.html"


def get_chart_data():
    category_counts = Item.objects.values("category").annotate(total=Count("category"))
    payment_counts = Payment.objects.values("status").annotate(total=Count("status"))

    paid_orders = Payment.objects.filter(paid=True)
    revenue_data = paid_orders.values("order_placed_at__date").annotate(
        total_revenue=Sum("total")
    )

    labels = []
    revenue_values = []

    for entry in revenue_data:
        labels.append(entry["order_placed_at__date"].strftime("%Y-%m-%d"))
        revenue_values.append(entry["total_revenue"])

    total_today_payments = Payment.objects.filter(
        order_placed_at__date=date.today()
    ).aggregate(Sum("total"))["total__sum"]
    today_payments = Payment.objects.filter(order_placed_at__date=date.today()).count()
    context = {
        "category_counts": category_counts,
        "payment_counts": payment_counts,
        "labels": labels,
        "revenue_values": revenue_values,
        "total_today_payments": total_today_payments,
        "today_payments": today_payments,
    }
    return context


def dashboard(request):
    context = get_chart_data()
    return render(request, "home/dashboard.html", context)


def chart(request):
    context = get_chart_data()
    return render(request, "home/chart.html", context)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def api_items(request):
    list_items = Item.objects.all()
    serializer = ItemSerializer(list_items, many=True)
    return Response(serializer.data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def api_get_item(request, slug):
    try:
        item = Item.objects.get(slug=slug)
        serializer = ItemSerializer(item)
        return Response(serializer.data)
    except Item.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)


@api_view(["DELETE"])
@authentication_classes([BasicAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated, IsSuperuser])
def api_delete_item(request, slug):
    try:
        item = Item.objects.get(slug=slug)
    except Item.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)

    item.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
@authentication_classes([BasicAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated, IsSuperuser])
def api_add_item(request):
    if request.method == "POST":
        serializer = ItemSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(["PUT"])
@authentication_classes([BasicAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated, IsSuperuser])
def api_update_item(request, slug):
    try:
        item = Item.objects.get(slug=slug)
    except Item.DoesNotExist:
        return Response({"message": "Item not found"}, status=status.HTTP_404_NOT_FOUND)

    if request.method == "PUT":
        serializer = ItemSerializer(item, data=request.data)

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    return Response(
        {"message": "Method not allowed"}, status=status.HTTP_405_METHOD_NOT_ALLOWED
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsSuperuser])
def auth(request):
    serializer = UserSerializer(request.user)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def api_today_payments(request):
    today = date.today()
    today_payments = Payment.objects.filter(order_placed_at__date=today)
    serializer = PaymentSerializer(today_payments, many=True)
    return Response(serializer.data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([])
def api_get_order(request, id):
    try:
        order = Payment.objects.get(id=id)
        serializer = PaymentSerializer(order)
        return Response(serializer.data)
    except Item.DoesNotExist:
        return Response(status=status.HTTP_404_NOT_FOUND)


@api_view(["GET"])
@authentication_classes([BasicAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated, IsSuperuser])
def api_customers(request):
    list_customers = User.objects.all()
    serializer = UserSerializer(list_customers, many=True)
    return Response(serializer.data)


@api_view(["GET"])
@authentication_classes([BasicAuthentication, SessionAuthentication])
@permission_classes([IsAuthenticated, IsSuperuser])
def api_customer_detail(request, user_id):
    user = User.objects.filter(id=user_id).first()
    if not user:
        return Response({"error": "User not found"}, status=404)

    orders = Payment.objects.filter(user=user, status='paid')
    orders_serializer = PaymentSerializer(orders, many=True)
    total_orders = orders.count()
    total_spent = orders.aggregate(total=Sum("total"))["total"] or 0

    user_serializer = UserSerializer(user)
    order_summary_serializer = OrderSummarySerializer(
        {
            "total_orders": total_orders,
            "total_spent": total_spent,
        }
    )

    response_data = {
        'user': user_serializer.data,
        'order_summary': order_summary_serializer.data,
    }
    return Response(response_data)


class OrderHistoryView(View):
    def get(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("home:login")

        if request.user.is_staff or request.user.is_superuser:
            orders = Order.objects.all()
        else:
            orders = Order.objects.filter(user=request.user)

        orders = orders.order_by("-placed_order_at")

        return render(
            request,
            "home/order_history.html",
            {"orders": orders}
        )
  
    
class OrderDetailView(View):
    def get(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect("home:login")

        order_id = kwargs.get("order_id")

        order = get_object_or_404(
            Order,
            id=order_id,
            user=request.user
        )

        return render(
            request,
            "home/order_detail.html",
            {"order": order}
        )

class UpdateOrderStatusView(View):
    def post(self, request, *args, **kwargs):
        order_id = request.POST.get("order_id")
        status = request.POST.get("status")

        valid_statuses = dict(ORDER_STATUS_CHOICES).keys()
        if status not in valid_statuses:
            return redirect("home:order-history")

        order = get_object_or_404(Order, id=order_id)

        if status == "cancelled" and order.status in ["shipping", "delivered"]:
            return redirect("home:order-history")

        order.status = status
        order.save(update_fields=["status"])

        return redirect("home:order-history")

class CancelOrderView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        order_id = kwargs.get("order_id")

        order = get_object_or_404(
            Order,
            id=order_id,
            user=request.user
        )

        if order.status in ["shipping", "delivered"]:
            return redirect("home:order-history")

        order.status = "cancelled"
        order.save(update_fields=["status"])

        return redirect("home:order-history")
    
def send_order_success_email(order):
    send_mail(
        subject='Đặt hàng thành công',
        message=f'''
Cảm ơn bạn đã đặt hàng!

Mã đơn: {order.id}
Tổng tiền: {order.total_price}
Trạng thái: {order.status}
        ''',
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[order.user.email],
    )