from datetime import timedelta

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import viewsets, mixins, status
from rest_framework.decorators import action
from rest_framework.response import Response

from ..models import (
    Event,
    EventSeat,
    EventLawnArea,
    PurchasedSeat,
    ReservedSeat,
    PurchasedLawnArea,
    ReservedLawnArea,
    Reservation,
    User,
)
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

    @action(detail=True, methods=['get'], url_path='availability')
    def availability(self, request, pk=None):
        event = self.get_object()

        purchased_seat_ids = PurchasedSeat.objects.filter(
            event_seat__event_seated_area__event=event
        ).values_list('event_seat_id', flat=True)
        reserved_seat_ids = ReservedSeat.objects.filter(
            event_seat__event_seated_area__event=event
        ).values_list('event_seat_id', flat=True)

        available_seats = EventSeat.objects.filter(
            event_seated_area__event=event
        ).exclude(pk__in=purchased_seat_ids).exclude(pk__in=reserved_seat_ids)

        lawn_areas = []
        for lawn_area in EventLawnArea.objects.filter(event=event):
            purchased = PurchasedLawnArea.objects.filter(
                event_lawn_area=lawn_area
            ).aggregate(total=Sum('spots_purchased'))['total'] or 0
            reserved = ReservedLawnArea.objects.filter(
                event_lawn_area=lawn_area
            ).aggregate(total=Sum('spots_reserved'))['total'] or 0
            spots_available = lawn_area.capacity - purchased - reserved

            if spots_available > 0:
                lawn_areas.append({
                    'id': lawn_area.id,
                    'name': lawn_area.name,
                    'capacity': lawn_area.capacity,
                    'price': lawn_area.price,
                    'spots_available': spots_available,
                    'spots_reserved': reserved,
                    'spots_purchased': purchased,
                })

        return Response({
            'event': event.id,
            'seats': [
                {
                    'id': seat.id,
                    'row_number': seat.row_number,
                    'seat_number': seat.seat_number,
                    'area_id': seat.event_seated_area.id,
                    'area_name': seat.event_seated_area.name,
                    'price': seat.price,
                }
                for seat in available_seats
            ],
            'lawn_areas': lawn_areas,
        })

    @action(detail=True, methods=['post'], url_path='reserve')
    def reserve(self, request, pk=None):
        event = self.get_object()
        customer_id = request.data.get('customer_id')
        seat_ids = request.data.get('seat_ids', [])
        lawn_requests = request.data.get('lawn_areas', [])

        if not customer_id:
            return Response(
                {'detail': 'customer_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(seat_ids, list) or not isinstance(lawn_requests, list):
            return Response(
                {'detail': 'seat_ids and lawn_areas must be lists.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not seat_ids and not lawn_requests:
            return Response(
                {'detail': 'At least one seat or lawn area is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(seat_ids) != len(set(seat_ids)):
            return Response(
                {'detail': 'seat_ids contains duplicate seat IDs.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            customer = User.objects.get(pk=customer_id)
        except (User.DoesNotExist, TypeError, ValueError):
            return Response(
                {'detail': 'Customer not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            with transaction.atomic():
                Event.objects.select_for_update().get(pk=event.pk)

                seats = list(EventSeat.objects.select_for_update().filter(
                    pk__in=seat_ids,
                    event_seated_area__event=event,
                ))
                found_seat_ids = {seat.pk for seat in seats}

                missing_seat_ids = set(seat_ids) - found_seat_ids
                if missing_seat_ids:
                    return Response(
                        {'detail': 'One or more seats do not belong to this event.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                unavailable_seat_ids = set(
                    PurchasedSeat.objects.filter(event_seat_id__in=found_seat_ids)
                    .values_list('event_seat_id', flat=True)
                ) | set(
                    ReservedSeat.objects.select_for_update().filter(
                        event_seat_id__in=found_seat_ids
                    ).values_list('event_seat_id', flat=True)
                )
                if unavailable_seat_ids:
                    return Response(
                        {'detail': 'One or more seats are no longer available.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                lawn_totals = {}
                for lawn_request in lawn_requests:
                    if not isinstance(lawn_request, dict):
                        return Response(
                            {'detail': 'Each lawn_areas item must be an object.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    lawn_id = lawn_request.get('id')
                    spots = lawn_request.get('spots')
                    if lawn_id is None or not isinstance(spots, int) or isinstance(spots, bool) or spots <= 0:
                        return Response(
                            {'detail': 'Each lawn area needs a positive integer spots value.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    if lawn_id in lawn_totals:
                        return Response(
                            {'detail': 'lawn_areas contains duplicate lawn area IDs.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    lawn_totals[lawn_id] = spots

                for lawn_id, spots in lawn_totals.items():
                    try:
                        lawn = EventLawnArea.objects.select_for_update().get(
                            pk=lawn_id,
                            event=event,
                        )
                    except (EventLawnArea.DoesNotExist, TypeError, ValueError):
                        return Response(
                            {'detail': 'One or more lawn areas do not belong to this event.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                    purchased = PurchasedLawnArea.objects.filter(
                        event_lawn_area=lawn
                    ).aggregate(total=Sum('spots_purchased'))['total'] or 0
                    reserved = ReservedLawnArea.objects.filter(
                        event_lawn_area=lawn
                    ).aggregate(total=Sum('spots_reserved'))['total'] or 0

                    if spots > lawn.capacity - purchased - reserved:
                        return Response(
                            {'detail': f'Not enough available spots in lawn area {lawn_id}.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )

                reservation = Reservation.objects.create(customer=customer)

                ReservedSeat.objects.bulk_create([
                    ReservedSeat(reservation=reservation, event_seat=seat)
                    for seat in seats
                ])

                reserved_lawn_areas = []
                for lawn_id, spots in lawn_totals.items():
                    reserved_lawn_areas.append(ReservedLawnArea(
                        reservation=reservation,
                        event_lawn_area=EventLawnArea.objects.get(pk=lawn_id),
                        spots_reserved=spots,
                    ))
                ReservedLawnArea.objects.bulk_create(reserved_lawn_areas)

                return Response(
                    {
                        'id': reservation.id,
                        'event': event.id,
                        'customer_id': customer.id,
                        'seat_ids': [seat.pk for seat in seats],
                        'lawn_areas': [
                            {'id': lawn_id, 'spots_reserved': spots}
                            for lawn_id, spots in lawn_totals.items()
                        ],
                    },
                    status=status.HTTP_201_CREATED,
                )
        except Exception:
            raise

    @action(detail=True, methods=['post'], url_path='purchase')
    def purchase(self, request, pk=None):
        event = self.get_object()
        reservation_id = request.data.get('reservation_id')

        if reservation_id is None:
            return Response(
                {'detail': 'reservation_id is required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            with transaction.atomic():
                reservation = Reservation.objects.select_for_update().get(
                    pk=reservation_id,
                )

                reserved_seats = list(ReservedSeat.objects.select_for_update().filter(
                    reservation=reservation,
                    event_seat__event_seated_area__event=event,
                ).select_related('event_seat'))
                reserved_lawn_areas = list(ReservedLawnArea.objects.select_for_update().filter(
                    reservation=reservation,
                    event_lawn_area__event=event,
                ).select_related('event_lawn_area'))

                reservation_seats = ReservedSeat.objects.filter(reservation=reservation)
                reservation_lawn_areas = ReservedLawnArea.objects.filter(reservation=reservation)

                if not reserved_seats and not reserved_lawn_areas:
                    return Response(
                        {'detail': 'Reservation has no inventory for this event or is already purchased.'},
                        status=status.HTTP_404_NOT_FOUND,
                    )

                seat_count = reservation_seats.count()
                lawn_count = reservation_lawn_areas.count()
                if seat_count != len(reserved_seats) or lawn_count != len(reserved_lawn_areas):
                    return Response(
                        {'detail': 'Reservation contains inventory for another event.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                seat_ids = [reserved.event_seat_id for reserved in reserved_seats]
                already_purchased = PurchasedSeat.objects.filter(
                    event_seat_id__in=seat_ids,
                ).exists()
                if already_purchased:
                    return Response(
                        {'detail': 'One or more reserved seats have already been purchased.'},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                lawn_ids = [reserved.event_lawn_area_id for reserved in reserved_lawn_areas]
                for lawn_id in dict.fromkeys(lawn_ids):
                    lawn = next(
                        reserved.event_lawn_area
                        for reserved in reserved_lawn_areas
                        if reserved.event_lawn_area_id == lawn_id
                    )
                    purchased = PurchasedLawnArea.objects.filter(
                        event_lawn_area=lawn
                    ).aggregate(total=Sum('spots_purchased'))['total'] or 0
                    reserved = ReservedLawnArea.objects.filter(
                        event_lawn_area=lawn
                    ).aggregate(total=Sum('spots_reserved'))['total'] or 0

                    if purchased + reserved > lawn.capacity:
                        return Response(
                            {'detail': f'Not enough capacity in lawn area {lawn_id}.'},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                    
                # Do additional check here to make sure that users have funds

                PurchasedSeat.objects.bulk_create([
                    PurchasedSeat(
                        event_seat=reserved.event_seat,
                        user=reservation.customer,
                    )
                    for reserved in reserved_seats
                ])
                PurchasedLawnArea.objects.bulk_create([
                    PurchasedLawnArea(
                        event_lawn_area=reserved.event_lawn_area,
                        user=reservation.customer,
                        spots_purchased=reserved.spots_reserved,
                    )
                    for reserved in reserved_lawn_areas
                ])

                # Send Email to user here with information

                reserved_seats_pks = [reserved.pk for reserved in reserved_seats]
                reserved_lawn_pks = [reserved.pk for reserved in reserved_lawn_areas]
                ReservedSeat.objects.filter(pk__in=reserved_seats_pks).delete()
                ReservedLawnArea.objects.filter(pk__in=reserved_lawn_pks).delete()

                return Response(
                    {
                        'reservation_id': reservation.id,
                        'event': event.id,
                        'customer_id': reservation.customer_id,
                        'purchased_seat_ids': seat_ids,
                        'purchased_lawn_areas': [
                            {
                                'id': reserved.event_lawn_area_id,
                                'spots_purchased': reserved.spots_reserved,
                            }
                            for reserved in reserved_lawn_areas
                        ],
                    },
                    status=status.HTTP_200_OK,
                )
        except Reservation.DoesNotExist:
            return Response(
                {'detail': 'Reservation not found.'},
                status=status.HTTP_404_NOT_FOUND,
            )

    @action(detail=False, methods=['post'], url_path='cleanup-reservations')
    def cleanup_reservations(self, request):
        cutoff = timezone.now() - timedelta(minutes=15)

        expired_reservations = Reservation.objects.filter(created_at__lt=cutoff)
        expired_ids = list(expired_reservations.values_list('id', flat=True))

        with transaction.atomic():
            deleted_count, _ = expired_reservations.delete()

        return Response({
            'deleted_reservation_ids': expired_ids,
            'deleted_objects': deleted_count,
        }, status=status.HTTP_200_OK)


class ReservationViewSet(
    viewsets.GenericViewSet,
    mixins.DestroyModelMixin,
):
    queryset = Reservation.objects.all()

    def destroy(self, request, *args, **kwargs):
        reservation = self.get_object()
        reservation_id = reservation.id

        with transaction.atomic():
            reservation.delete()

        return Response(
            {'deleted_reservation_id': reservation_id},
            status=status.HTTP_200_OK,
        )