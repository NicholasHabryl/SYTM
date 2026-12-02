from django.test import TestCase
from django.core.management import call_command
from rest_framework.test import APIClient

from .models import Venue, Event

class BaseTestClass(TestCase):

    def setUp(self):
        self.client = APIClient()
        # call_command('loaddata', 'initial_data.json')  # Load initial data from JSON fixture


class EventTestCase(BaseTestClass):

    def test_get_events(self):
        # Create a venue
        venue = Venue.objects.create(name='Test Venue', address='123 Test St')

        # Create an event
        event = Event.objects.create(venue=venue, date='2024-01-01T00:00:00Z', name='Test Event')

        # Make a GET request to the events endpoint
        response = self.client.get('/api/events/', format='json')

        print(response)  # Print the response JSON for debugging

        # Check that the response is 200 OK
        self.assertEqual(response.status_code, 200)

        self.assertEqual(response.json(), 1) 

