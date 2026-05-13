import json
from datetime import date as today_class
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib import messages
from django.db.models import Count, Sum, Q
from django.core.mail import send_mail
from django.conf import settings
from django.http import JsonResponse

from .models import Schedule, Booking, BookingSeat, Passenger, Bus, Route, UserProfile


def get_or_create_profile(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


# ── LANDING ──────────────────────────────────────────────────────────
def landing(request):
    if request.user.is_authenticated:
        return redirect('home')
    return render(request, 'landing.html')


# ── HOME ─────────────────────────────────────────────────────────────
@login_required(login_url='/login/')
def home(request):
    routes = Route.objects.all()
    # All unique city names for autocomplete
    sources = list(Route.objects.values_list('source', flat=True).distinct())
    dests   = list(Route.objects.values_list('destination', flat=True).distinct())
    cities  = sorted(set(sources + dests))
    return render(request, 'home.html', {'routes': routes, 'cities': cities})


# ── CITY AUTOCOMPLETE API ─────────────────────────────────────────────
def city_autocomplete(request):
    q = request.GET.get('q', '').strip()
    if len(q) < 1:
        return JsonResponse({'cities': []})
    sources = Route.objects.filter(source__icontains=q).values_list('source', flat=True)
    dests   = Route.objects.filter(destination__icontains=q).values_list('destination', flat=True)
    cities  = sorted(set(list(sources) + list(dests)))[:10]
    return JsonResponse({'cities': cities})


# ── SEARCH ───────────────────────────────────────────────────────────
def search_bus(request):
    if request.method == "POST":
        source      = request.POST.get('source', '').strip()
        destination = request.POST.get('destination', '').strip()
        date_str    = request.POST.get('date', '')

        try:
            from datetime import datetime
            travel_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except Exception:
            messages.error(request, "Invalid date selected.")
            return redirect('home')

        # Match specific-date schedules OR daily schedules on this route
        buses = Schedule.objects.filter(
            route__source__iexact=source,
            route__destination__iexact=destination,
        ).filter(
            Q(is_daily=True) | Q(date=travel_date)
        ).select_related('bus', 'route')

        return render(request, 'search.html', {
            'buses':       buses,
            'source':      source,
            'destination': destination,
            'date':        date_str,
            'travel_date': travel_date,
        })
    return redirect('home')


# ── SEATS ────────────────────────────────────────────────────────────
@login_required(login_url='/login/')
def view_seats(request, schedule_id):
    schedule    = get_object_or_404(Schedule, id=schedule_id)
    travel_date = request.GET.get('date') or str(today_class.today())

    booked_seats = list(
        BookingSeat.objects.filter(
            booking__schedule=schedule,
            booking__status='CONFIRMED',
            booking__travel_date=travel_date,
        ).values_list('seat_number', flat=True)
    )
    total_seats = schedule.bus.total_seats
    seats_list  = list(range(1, total_seats + 1))
    rows = [seats_list[i:i+4] for i in range(0, len(seats_list), 4)]

    return render(request, 'seats.html', {
        'schedule':        schedule,
        'rows':            rows,
        'booked':          booked_seats,
        'available_count': total_seats - len(booked_seats),
        'travel_date':     travel_date,
    })


# ── PASSENGER DETAILS ─────────────────────────────────────────────────
@login_required(login_url='/login/')
def passenger_details(request, schedule_id):
    schedule    = get_object_or_404(Schedule, id=schedule_id)
    travel_date = request.GET.get('date') or request.POST.get('travel_date') or str(today_class.today())

    selected_seats_json = request.GET.get('seats') or request.POST.get('seats', '')
    try:
        selected_seats = json.loads(selected_seats_json)
        if not isinstance(selected_seats, list) or len(selected_seats) == 0:
            raise ValueError
        selected_seats = [int(s) for s in selected_seats]
    except Exception:
        messages.error(request, "Please select at least one seat.")
        return redirect('view_seats', schedule_id=schedule_id)

    already_booked = BookingSeat.objects.filter(
        booking__schedule=schedule,
        booking__status='CONFIRMED',
        booking__travel_date=travel_date,
        seat_number__in=selected_seats,
    ).values_list('seat_number', flat=True)
    if already_booked:
        messages.error(request, f"Seat(s) {list(already_booked)} just got booked. Please reselect.")
        return redirect('view_seats', schedule_id=schedule_id)

    if request.method == "POST":
        passengers = []
        for seat in selected_seats:
            name   = request.POST.get(f'name_{seat}', '').strip()
            age    = request.POST.get(f'age_{seat}', 18)
            gender = request.POST.get(f'gender_{seat}', 'Male')
            if not name:
                messages.error(request, f"Please enter passenger name for seat {seat}.")
                return render(request, 'passenger_details.html', {
                    'schedule': schedule, 'selected_seats': selected_seats,
                    'seats_json': selected_seats_json, 'travel_date': travel_date,
                })
            passengers.append({'seat': seat, 'name': name, 'age': int(age), 'gender': gender})

        request.session['passengers']     = passengers
        request.session['selected_seats'] = selected_seats
        request.session['schedule_id']    = schedule_id
        request.session['travel_date']    = travel_date
        return redirect('payment_multi', schedule_id=schedule_id)

    return render(request, 'passenger_details.html', {
        'schedule':       schedule,
        'selected_seats': selected_seats,
        'seats_json':     selected_seats_json,
        'travel_date':    travel_date,
    })


# ── PAYMENT ──────────────────────────────────────────────────────────
@login_required(login_url='/login/')
def payment_multi(request, schedule_id):
    schedule       = get_object_or_404(Schedule, id=schedule_id)
    passengers     = request.session.get('passengers', [])
    selected_seats = request.session.get('selected_seats', [])
    travel_date    = request.session.get('travel_date', str(today_class.today()))

    if not passengers:
        messages.error(request, "Session expired. Please start again.")
        return redirect('view_seats', schedule_id=schedule_id)

    total_amount = schedule.price * len(selected_seats)

    if request.method == "POST":
        already_booked = BookingSeat.objects.filter(
            booking__schedule=schedule,
            booking__status='CONFIRMED',
            booking__travel_date=travel_date,
            seat_number__in=selected_seats,
        ).values_list('seat_number', flat=True)
        if already_booked:
            messages.error(request, f"Seat(s) {list(already_booked)} just booked. Please reselect.")
            for k in ['passengers','selected_seats','schedule_id','travel_date']:
                request.session.pop(k, None)
            return redirect('view_seats', schedule_id=schedule_id)

        booking = Booking.objects.create(
            user=request.user,
            schedule=schedule,
            travel_date=travel_date,
            total_amount=total_amount,
        )
        for p in passengers:
            passenger = Passenger.objects.create(
                name=p['name'], age=p['age'], gender=p['gender']
            )
            BookingSeat.objects.create(
                booking=booking,
                seat_number=p['seat'],
                passenger=passenger,
            )

        for k in ['passengers','selected_seats','schedule_id','travel_date']:
            request.session.pop(k, None)

        send_booking_email(request.user, booking)
        messages.success(request, f"Booking confirmed! ID: {booking.booking_id}")
        return redirect('booking_confirmation', booking_id=booking.booking_id)

    return render(request, 'payment.html', {
        'schedule':     schedule,
        'passengers':   passengers,
        'total_amount': total_amount,
        'num_seats':    len(selected_seats),
        'travel_date':  travel_date,
    })


# ── EMAIL ─────────────────────────────────────────────────────────────
def send_booking_email(user, booking):
    if not user.email:
        return
    try:
        subject = f"GoBye Booking Confirmed — {booking.booking_id}"
        seats_info = "\n".join([
            f"  Seat {bs.seat_number} — {bs.passenger.name} (Age {bs.passenger.age}, {bs.passenger.gender})"
            for bs in booking.seats.all()
        ])
        body = f"""
Dear {user.get_full_name() or user.username},

Your booking is confirmed! 🎉

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  BOOKING ID   : {booking.booking_id}
  ROUTE        : {booking.schedule.route.source} → {booking.schedule.route.destination}
  TRAVEL DATE  : {booking.travel_date}
  DEPARTURE    : {booking.schedule.departure_time}
  BUS          : {booking.schedule.bus.name}
  TOTAL AMOUNT : ₹{booking.total_amount}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━

PASSENGERS & SEATS:
{seats_info}

Please arrive 15 minutes before departure.

Thank you for choosing GoBye!
— GoBye Team
        """.strip()
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
    except Exception:
        pass


# ── BOOKING CONFIRMATION ──────────────────────────────────────────────
@login_required(login_url='/login/')
def booking_confirmation(request, booking_id):
    booking = get_object_or_404(Booking, booking_id=booking_id, user=request.user)
    return render(request, 'booking_success.html', {'booking': booking})


# ── DOWNLOAD TICKET ───────────────────────────────────────────────────
@login_required(login_url='/login/')
def download_ticket(request, booking_id):
    booking = get_object_or_404(Booking, booking_id=booking_id, user=request.user)
    return render(request, 'ticket_print.html', {'booking': booking})


# ── MY BOOKINGS ───────────────────────────────────────────────────────
@login_required(login_url='/login/')
def my_bookings(request):
    bookings = Booking.objects.filter(
        user=request.user
    ).prefetch_related('seats__passenger').order_by('-booked_at')
    return render(request, 'my_bookings.html', {'bookings': bookings})


# ── CANCEL BOOKING ────────────────────────────────────────────────────
@login_required(login_url='/login/')
def cancel_booking(request, booking_id):
    booking = get_object_or_404(Booking, booking_id=booking_id, user=request.user)
    if booking.status == 'CONFIRMED':
        booking.status = 'CANCELLED'
        booking.save()
        if request.user.email:
            send_mail(
                f"GoBye Booking Cancelled — {booking_id}",
                f"Your booking {booking_id} has been cancelled.\n\n— GoBye Team",
                settings.DEFAULT_FROM_EMAIL,
                [request.user.email],
                fail_silently=True,
            )
        messages.success(request, f"Booking {booking_id} cancelled.")
    return redirect('my_bookings')


# ── AUTH ──────────────────────────────────────────────────────────────
def register_user(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == "POST":
        first_name = request.POST.get('first_name','').strip()
        last_name  = request.POST.get('last_name','').strip()
        username   = request.POST.get('username','').strip()
        email      = request.POST.get('email','').strip()
        password   = request.POST.get('password','')
        confirm    = request.POST.get('confirm','')
        if not username or not password:
            messages.error(request, "Username and password are required.")
            return render(request, 'register.html')
        if password != confirm:
            messages.error(request, "Passwords do not match.")
            return render(request, 'register.html')
        if len(password) < 6:
            messages.error(request, "Password must be at least 6 characters.")
            return render(request, 'register.html')
        if User.objects.filter(username=username).exists():
            messages.error(request, "Username already taken.")
            return render(request, 'register.html')
        if email and User.objects.filter(email=email).exists():
            messages.error(request, "Email already in use.")
            return render(request, 'register.html')
        user = User.objects.create_user(
            username=username, password=password,
            email=email, first_name=first_name, last_name=last_name
        )
        get_or_create_profile(user)
        login(request, user)
        messages.success(request, f"Welcome, {first_name or username}!")
        return redirect('home')
    return render(request, 'register.html')


def login_user(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == "POST":
        username = request.POST.get('username','').strip()
        password = request.POST.get('password','')
        if not username or not password:
            messages.error(request, "Enter both username and password.")
            return render(request, 'login.html', {'username': username})
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            get_or_create_profile(user)
            return redirect(request.GET.get('next', '/home/'))
        messages.error(request, "Invalid username or password.")
        return render(request, 'login.html', {'username': username})
    return render(request, 'login.html')


def logout_user(request):
    logout(request)
    messages.success(request, "Logged out successfully.")
    return redirect('landing')


# ── PROFILE ───────────────────────────────────────────────────────────
@login_required(login_url='/login/')
def profile(request):
    get_or_create_profile(request.user)
    bookings    = Booking.objects.filter(user=request.user).prefetch_related('seats').order_by('-booked_at')
    total       = bookings.count()
    confirmed   = bookings.filter(status='CONFIRMED').count()
    cancelled   = bookings.filter(status='CANCELLED').count()
    total_spent = bookings.filter(status='CONFIRMED').aggregate(s=Sum('total_amount'))['s'] or 0
    recent      = bookings[:3]
    return render(request, 'profile.html', {
        'total': total, 'confirmed': confirmed,
        'cancelled': cancelled, 'total_spent': total_spent,
        'recent': recent,
    })


@login_required(login_url='/login/')
def edit_profile(request):
    profile = get_or_create_profile(request.user)
    if request.method == "POST":
        first_name = request.POST.get('first_name','').strip()
        last_name  = request.POST.get('last_name','').strip()
        email      = request.POST.get('email','').strip()
        phone      = request.POST.get('phone','').strip()
        gender     = request.POST.get('gender','').strip()
        if email and User.objects.filter(email=email).exclude(pk=request.user.pk).exists():
            messages.error(request, "Email already used by another account.")
            return redirect('edit_profile')
        request.user.first_name = first_name
        request.user.last_name  = last_name
        request.user.email      = email
        request.user.save()
        profile.phone  = phone
        profile.gender = gender
        if 'photo' in request.FILES:
            profile.photo = request.FILES['photo']
        profile.save()
        messages.success(request, "Profile updated!")
        return redirect('profile')
    return render(request, 'edit_profile.html', {'profile': profile})


@login_required(login_url='/login/')
def change_password(request):
    if request.method == "POST":
        current = request.POST.get('current_password','')
        new_pw  = request.POST.get('new_password','')
        confirm = request.POST.get('confirm_password','')
        if not request.user.check_password(current):
            messages.error(request, "Current password is incorrect.")
            return render(request, 'change_password.html')
        if len(new_pw) < 6:
            messages.error(request, "New password must be at least 6 characters.")
            return render(request, 'change_password.html')
        if new_pw != confirm:
            messages.error(request, "Passwords do not match.")
            return render(request, 'change_password.html')
        request.user.set_password(new_pw)
        request.user.save()
        update_session_auth_hash(request, request.user)
        messages.success(request, "Password changed!")
        return redirect('profile')
    return render(request, 'change_password.html')


# ── ADMIN DASHBOARD ───────────────────────────────────────────────────
@login_required(login_url='/login/')
def admin_dashboard(request):
    if not request.user.is_superuser:
        messages.error(request, "Access denied.")
        return redirect('home')
    total_buses    = Bus.objects.count()
    total_bookings = Booking.objects.filter(status='CONFIRMED').count()
    total_revenue  = Booking.objects.filter(status='CONFIRMED').aggregate(
                        total=Sum('total_amount'))['total'] or 0
    route_stats = (
        Booking.objects.filter(status='CONFIRMED')
        .values('schedule__route__source','schedule__route__destination')
        .annotate(total=Count('id')).order_by('-total')
    )
    recent_bookings = Booking.objects.select_related(
        'user','schedule__bus','schedule__route'
    ).prefetch_related('seats__passenger').order_by('-booked_at')[:10]
    return render(request, 'admin_dashboard.html', {
        'total_buses': total_buses, 'total_bookings': total_bookings,
        'total_revenue': total_revenue, 'route_stats': route_stats,
        'recent_bookings': recent_bookings,
    })


# ── ADMIN BUS LIST ────────────────────────────────────────────────────
@login_required(login_url='/login/')
def admin_bus_list(request):
    if not request.user.is_superuser:
        return redirect('home')
    buses = Bus.objects.all()
    bus_data = []
    for bus in buses:
        schedules = Schedule.objects.filter(bus=bus).select_related('route')
        routes = []
        for sch in schedules:
            booked = BookingSeat.objects.filter(
                booking__schedule=sch, booking__status='CONFIRMED'
            ).count()
            routes.append({
                'schedule': sch,
                'booked':   booked,
                'available': bus.total_seats - booked,
            })
        bus_data.append({'bus': bus, 'routes': routes})
    return render(request, 'admin_bus_list.html', {'bus_data': bus_data})


# ── ADMIN CONFIRMED BOOKINGS ──────────────────────────────────────────
@login_required(login_url='/login/')
def admin_confirmed_bookings(request):
    if not request.user.is_superuser:
        return redirect('home')
    bookings = (
        Booking.objects.filter(status='CONFIRMED')
        .select_related('user','schedule__bus','schedule__route')
        .prefetch_related('seats__passenger')
        .order_by('-booked_at')
    )
    total_revenue = bookings.aggregate(t=Sum('total_amount'))['t'] or 0
    return render(request, 'admin_confirmed_bookings.html', {
        'bookings': bookings,
        'total_revenue': total_revenue,
        'count': bookings.count(),
    })