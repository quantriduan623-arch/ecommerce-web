from django.contrib import admin

from .models import *


class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'status', 'display_total_price', 'placed_order_at', 'address')
    list_filter = ('status', 'placed_order_at')
    search_fields = ('user__username', 'id')
    readonly_fields = ('id', 'user', 'placed_order_at', 'items')
    list_editable = ('status',)

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('items', 'user')
    
    def display_total_price(self, obj):
        return obj.get_total()
    
    display_total_price.short_description = "Tổng tiền"


admin.site.register(Item)
admin.site.register(LineItem)
admin.site.register(Cart)
admin.site.register(Address)
admin.site.register(Profile)
admin.site.register(Order, OrderAdmin)
admin.site.register(Payment)
admin.site.register(Guest)