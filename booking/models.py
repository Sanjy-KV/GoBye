from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    GENDER_CHOICES = [('Male','Male'),('Female','Female'),('Other','Other')]
    user   = models.OneToOneField(User, on_delete=models.CASCADE)
    phone  = models.CharField(max_length=15, blank=True, default='')
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, blank=True, default='')
    dob    = models.DateField(null=True, blank=True)
    photo  = models.ImageField(upload_to='profile_photos/', null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} Profile"

    def has_photo(self):
        """Returns True if user has uploaded a real photo"""
        return bool(self.photo and self.photo.name)

    def get_avatar(self):
        """Returns emoji avatar — used only when no photo"""
        avatars = ['🧑','👩','👨','🧔','👱','🧕','👴','👵']
        return avatars[self.user.id % len(avatars)]

    def get_photo_url(self):
        """Safe photo URL — returns None if no photo"""
        if self.has_photo():
            try:
                return self.photo.url
            except Exception:
                return None
        return None


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    if hasattr(instance, 'userprofile'):
        instance.userprofile.save()


class Bus(models.Model):
    BUS_TYPES = [
        ('AC','AC Sleeper'),('NON_AC','Non-AC Sleeper'),
        ('SEMI_AC','Semi-AC'),('LUXURY','Luxury'),
    ]
    name        = models.CharField(max_length=100)
    bus_number  = models.CharField(max_length=20, unique=True, default='BUS001')
    bus_type    = models.CharField(max_length=20, choices=BUS_TYPES, default='AC')
    total_seats = models.IntegerField(default=40)
    amenities   = models.TextField(blank=True, default='WiFi, Charging Point, Blanket')

    def __str__(self):
        return f"{self.name} ({self.bus_number})"


class Route(models.Model):
    source      = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    distance_km = models.IntegerField(default=0)

    def __str__(self):
        return f"{self.source} → {self.destination}"


class Schedule(models.Model):
    bus            = models.ForeignKey(Bus, on_delete=models.CASCADE)
    route          = models.ForeignKey(Route, on_delete=models.CASCADE)
    date           = models.DateField(null=True, blank=True)
    is_daily       = models.BooleanField(default=False,
                        help_text="Tick this if bus runs every day on this route")
    departure_time = models.TimeField()
    arrival_time   = models.TimeField(null=True, blank=True)
    price          = models.DecimalField(max_digits=8, decimal_places=2, default=500.00)

    def __str__(self):
        if self.is_daily:
            return f"{self.bus} - {self.route} (Daily)"
        return f"{self.bus} - {self.route} ({self.date})"

    def available_seats_for_date(self, date):
        booked = BookingSeat.objects.filter(
            booking__schedule=self,
            booking__status='CONFIRMED',
            booking__travel_date=date,
        ).count()
        return self.bus.total_seats - booked

    def available_seats(self):
        booked = BookingSeat.objects.filter(
            booking__schedule=self,
            booking__status='CONFIRMED',
        ).count()
        return self.bus.total_seats - booked


class Passenger(models.Model):
    GENDER_CHOICES = [('Male','Male'),('Female','Female'),('Other','Other')]
    name   = models.CharField(max_length=100)
    age    = models.IntegerField(default=18)
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES, default='Male')

    def __str__(self):
        return self.name


class Booking(models.Model):
    STATUS_CHOICES = [('CONFIRMED','Confirmed'),('CANCELLED','Cancelled')]
    user         = models.ForeignKey(User, on_delete=models.CASCADE)
    schedule     = models.ForeignKey(Schedule, on_delete=models.CASCADE)
    travel_date  = models.DateField(null=True, blank=True)
    booked_at    = models.DateTimeField(auto_now_add=True)
    status       = models.CharField(max_length=20, choices=STATUS_CHOICES, default='CONFIRMED')
    booking_id   = models.CharField(max_length=20, unique=True, blank=True)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def save(self, *args, **kwargs):
        if not self.booking_id:
            import random, string
            self.booking_id = 'BK' + ''.join(random.choices(string.digits, k=8))
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.booking_id} - {self.user}"


class BookingSeat(models.Model):
    booking     = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='seats')
    seat_number = models.IntegerField()
    passenger   = models.OneToOneField(Passenger, on_delete=models.CASCADE)

    def __str__(self):
        return f"Seat {self.seat_number} - {self.passenger.name}"