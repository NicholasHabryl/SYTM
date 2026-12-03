from django.test import TestCase
from django.utils import timezone
from datetime import timedelta
from rest_framework.test import APIClient

from .models import (
    Venue,
    Event,
    EventSeatedArea,
    EventSeat,
    EventLawnArea,
    User,
    Reservation,
    ReservedSeat,
    ReservedLawnArea,
    PurchasedSeat,
    PurchasedLawnArea,
)

class BaseTestClass(TestCase):

    def setUp(self):
        self.client = APIClient()
        
        # Mock Data
        venue = Venue.objects.create(name='Test Venue', address='123 Test St')

        event = Event.objects.create(
            venue=venue,
            date='2024-01-01T00:00:00Z',
            name='Test Event',
        )
        seated_area = EventSeatedArea.objects.create(
            venue=venue,
            name='Main Floor',
            event=event,
        )
        EventSeat.objects.create(
            area=seated_area,
            row_number='A',
            seat_number='1',
            event_seated_area=seated_area,
            price='25.00',
        )
        reserved_seat = EventSeat.objects.create(
            area=seated_area,
            row_number='A',
            seat_number='2',
            event_seated_area=seated_area,
            price='25.00',
        )
        reserved_lawn = EventLawnArea.objects.create(
            venue=venue,
            name='North Lawn',
            capacity=100,
            event=event,
            price='10.00',
        )

        customer = User.objects.create(
            username='test-user',
            email='test@example.com',
            password='not-used',
            display_name='Test User',
        )
        reservation = Reservation.objects.create(customer=customer)
        ReservedSeat.objects.create(
            reservation=reservation,
            event_seat=reserved_seat,
        )
        ReservedLawnArea.objects.create(
            reservation=reservation,
            event_lawn_area=reserved_lawn,
            spots_reserved=30,
        )


class EventTestCase(BaseTestClass):

    def test_get_events(self):
        response = self.client.get('/api/events/', format='json')

        # Check that the response is 200 OK
        self.assertEqual(response.status_code, 200)

        self.assertEqual(len(response.json()), 1)

    def test_event_availability(self):
        response = self.client.get(
            f'/api/events/1/availability/',
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual([seat['id'] for seat in data['seats']], [1])
        self.assertEqual(data['lawn_areas'][0]['spots_available'], 70)

    def test_create_reservation(self):
        event = Event.objects.get(name='Test Event')
        available_seat = EventSeat.objects.filter(
            event_seated_area__event=event,
            seat_number='1',
        ).get()
        lawn = EventLawnArea.objects.get(event=event)

        response = self.client.post(
            f'/api/events/{event.id}/reserve/',
            {
                'customer_id': 1,
                'seat_ids': [available_seat.id],
                'lawn_areas': [{'id': lawn.id, 'spots': 20}],
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['seat_ids'], [available_seat.id])
        self.assertEqual(data['lawn_areas'], [{'id': lawn.id, 'spots_reserved': 20}])
        self.assertTrue(ReservedSeat.objects.filter(
            reservation_id=data['id'],
            event_seat=available_seat,
        ).exists())

    def test_create_reservation_rejects_reserved_seat(self):
        event = Event.objects.get(name='Test Event')
        customer = User.objects.get(username='test-user')
        reserved_seat = EventSeat.objects.filter(
            event_seated_area__event=event,
            seat_number='2',
        ).get()

        response = self.client.post(
            f'/api/events/{event.id}/reserve/',
            {
                'customer_id': customer.id,
                'seat_ids': [reserved_seat.id],
                'lawn_areas': [],
            },
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('no longer available', response.json()['detail'])

    def test_create_reservation_rejects_lawn_overbooking(self):
        event = Event.objects.get(name='Test Event')
        customer = User.objects.get(username='test-user')
        lawn = EventLawnArea.objects.get(event=event)

        response = self.client.post(
            f'/api/events/{event.id}/reserve/',
            {
                'customer_id': customer.id,
                'seat_ids': [],
                'lawn_areas': [{'id': lawn.id, 'spots': 71}],
            },
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('Not enough available spots', response.json()['detail'])

    def test_purchase_reservation(self):
        event = Event.objects.get(name='Test Event')
        customer = User.objects.get(username='test-user')
        reservation = Reservation.objects.get(customer=customer)

        reserved_seat = ReservedSeat.objects.get(reservation=reservation)
        reserved_lawn = ReservedLawnArea.objects.get(reservation=reservation)

        response = self.client.post(
            f'/api/events/{event.id}/purchase/',
            {'reservation_id': reservation.id},
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['purchased_seat_ids'], [reserved_seat.event_seat_id])
        self.assertEqual(data['purchased_lawn_areas'], [
            {
                'id': reserved_lawn.event_lawn_area_id,
                'spots_purchased': reserved_lawn.spots_reserved,
            }
        ])

        self.assertTrue(PurchasedSeat.objects.filter(
            event_seat=reserved_seat.event_seat,
            user=customer,
        ).exists())
        self.assertTrue(PurchasedLawnArea.objects.filter(
            event_lawn_area=reserved_lawn.event_lawn_area,
            user=customer,
            spots_purchased=reserved_lawn.spots_reserved,
        ).exists())

        self.assertFalse(ReservedSeat.objects.filter(reservation=reservation).exists())
        self.assertFalse(ReservedLawnArea.objects.filter(reservation=reservation).exists())

    def test_purchase_reservation_rejects_unknown_reservation(self):
        event = Event.objects.get(name='Test Event')

        response = self.client.post(
            f'/api/events/{event.id}/purchase/',
            {'reservation_id': 99999},
            format='json',
        )

        self.assertEqual(response.status_code, 404)

    def test_cleanup_expired_reservations(self):

        reservation = Reservation.objects.get()
        reservation.created_at = timezone.now() - timedelta(minutes=16)
        reservation.save(update_fields=['created_at'])

        response = self.client.post(
            '/api/events/cleanup-reservations/',
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['deleted_reservation_ids'], [reservation.id])
        self.assertFalse(Reservation.objects.filter(id=reservation.id).exists())
        self.assertFalse(ReservedSeat.objects.filter(reservation_id=reservation.id).exists())
        self.assertFalse(ReservedLawnArea.objects.filter(reservation_id=reservation.id).exists())

    def test_manual_reservation_delete(self):
        reservation = Reservation.objects.get()

        response = self.client.delete(
            f'/api/reservations/{reservation.id}/',
            format='json',
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['deleted_reservation_id'], reservation.id)
        self.assertFalse(Reservation.objects.filter(id=reservation.id).exists())

