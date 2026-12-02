from django.db import models


class User(models.Model):
    username = models.CharField(max_length=255)
    email = models.EmailField()
    password = models.CharField(max_length=255)
    display_name = models.CharField(max_length=255)


# Physical Venue Models
# --------------------------------------------------------------
class Venue(models.Model):
    name = models.CharField(max_length=255)
    address = models.TextField()
    
class Area(models.Model):
    # FK
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE)

    name = models.CharField(max_length=255)
    
class LawnArea(Area):
    capacity = models.IntegerField()

class SeatedArea(Area):
    pass


class Seat(models.Model):
    # FK
    area = models.ForeignKey(SeatedArea, on_delete=models.CASCADE)

    row_number = models.CharField(max_length=10)
    seat_number = models.CharField(max_length=10)

# --------------------------------------------------------------
# Physical Venue Models


# Event Models
# --------------------------------------------------------------

class Event(models.Model):
    # FK
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE)

    date = models.DateTimeField()
    name = models.CharField(max_length=255)

class EventLawnArea(LawnArea):
    # FK
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    price = models.DecimalField(max_digits=10, decimal_places=2)

class EventSeatedArea(SeatedArea):
    # FK
    event = models.ForeignKey(Event, on_delete=models.CASCADE)

class EventSeat(Seat):
    # FK
    event_seated_area = models.ForeignKey(EventSeatedArea, on_delete=models.CASCADE)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    
# --------------------------------------------------------------
# Event Models


# Transaction Models
# --------------------------------------------------------------

class Reservation(models.Model):
    # FK
    customer = models.ForeignKey(User, on_delete=models.CASCADE)

    created_at = models.DateTimeField(auto_now_add=True)

class ReservedSeat(models.Model):
    # FK
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE)
    event_seat = models.ForeignKey(EventSeat, on_delete=models.CASCADE)

class ReservedLawnArea(models.Model):
    # FK
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE)
    event_lawn_area = models.ForeignKey(EventLawnArea, on_delete=models.CASCADE)

    spots_reserved = models.IntegerField()

class PurchasedSeat(models.Model):
    # FK
    event_seat = models.ForeignKey(EventSeat, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

class PurchasedLawnArea(models.Model):
    # FK
    event_lawn_area = models.ForeignKey(EventLawnArea, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    spots_purchased = models.IntegerField()

# --------------------------------------------------------------
# Transaction Models