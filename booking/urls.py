from django.urls import path
from . import views

urlpatterns = [
    path('',        views.landing,    name='landing'),
    path('home/',   views.home,       name='home'),
    path('search/', views.search_bus, name='search_bus'),

    # autocomplete API
    path('api/cities/', views.city_autocomplete, name='city_autocomplete'),

    path('seats/<int:schedule_id>/',               views.view_seats,          name='view_seats'),
    path('passengers/<int:schedule_id>/',          views.passenger_details,   name='passenger_details'),
    path('payment/<int:schedule_id>/',             views.payment_multi,       name='payment_multi'),
    path('booking/confirmation/<str:booking_id>/', views.booking_confirmation, name='booking_confirmation'),
    path('booking/download/<str:booking_id>/',     views.download_ticket,     name='download_ticket'),

    path('my-bookings/',             views.my_bookings,    name='my_bookings'),
    path('cancel/<str:booking_id>/', views.cancel_booking, name='cancel_booking'),

    path('profile/',          views.profile,         name='profile'),
    path('profile/edit/',     views.edit_profile,    name='edit_profile'),
    path('profile/password/', views.change_password, name='change_password'),

    path('login/',    views.login_user,    name='login'),
    path('register/', views.register_user, name='register'),
    path('logout/',   views.logout_user,   name='logout'),

    path('dashboard/',                    views.admin_dashboard,          name='admin_dashboard'),
    path('dashboard/buses/',              views.admin_bus_list,           name='admin_bus_list'),
    path('dashboard/confirmed-bookings/', views.admin_confirmed_bookings, name='admin_confirmed_bookings'),
]