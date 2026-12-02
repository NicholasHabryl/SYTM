from django.urls import path
from rest_framework.routers import DefaultRouter
from . import viewsets

router = DefaultRouter()
router.register("events", viewsets.events.EventViewSet, basename="events")
router.register("reservations", viewsets.events.ReservationViewSet, basename="reservations")

urlpatterns = router.urls