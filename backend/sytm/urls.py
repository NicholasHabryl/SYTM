from django.urls import path
from rest_framework.routers import DefaultRouter
from . import viewsets

urlpatterns = [
    path('events/', viewsets.events.EventViewSet.as_view({'get': 'list'}), name='event-list'),
]
router = DefaultRouter(trailing_slash=False)
router.register("events", viewsets.events.EventViewSet, basename="events")