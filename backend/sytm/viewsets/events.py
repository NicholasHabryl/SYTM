from rest_framework import viewsets, mixins
from ..models import Event
from ..serializers import EventSerializer

class EventViewSet(
    viewsets.GenericViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
):
    """
    A viewset that provides the standard actions for Event model.
    """
    model = Event
    queryset = Event.objects.all()
    serializer_class = EventSerializer