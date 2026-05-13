from django.contrib import admin
from .models import Bus, Route, Schedule, Booking, BookingSeat, Passenger, UserProfile


@admin.register(Bus)
class BusAdmin(admin.ModelAdmin):
    list_display  = ['name', 'bus_number', 'bus_type', 'total_seats']
    list_filter   = ['bus_type']
    search_fields = ['name', 'bus_number']


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display  = ['source', 'destination', 'distance_km']
    search_fields = ['source', 'destination']


@admin.register(Schedule)
class ScheduleAdmin(admin.ModelAdmin):
    list_display  = ['bus', 'route', 'is_daily', 'date', 'departure_time', 'price']
    list_filter   = ['is_daily', 'date', 'route']
    search_fields = ['bus__name', 'route__source', 'route__destination']

    # show date field only when is_daily is False
    fieldsets = [
        ('Bus & Route', {
            'fields': ['bus', 'route', 'price']
        }),
        ('Schedule Type', {
            'fields'      : ['is_daily', 'date'],
            'description' : 'Tick "Is daily" for buses that run every day. Leave date empty for daily buses.',
        }),
        ('Timings', {
            'fields': ['departure_time', 'arrival_time']
        }),
    ]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display  = ['booking_id', 'user', 'schedule', 'travel_date', 'status', 'total_amount', 'booked_at']
    list_filter   = ['status', 'travel_date']
    search_fields = ['booking_id', 'user__username']


@admin.register(BookingSeat)
class BookingSeatAdmin(admin.ModelAdmin):
    list_display = ['booking', 'seat_number', 'passenger']


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = ['name', 'age', 'gender']