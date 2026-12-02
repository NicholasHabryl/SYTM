# SYTM Backend

SYTM is a Django REST API for venue areas, events, seats, reservations, and purchases.

## Assumptions

Design for the service began with looking at how venues are structured in real life. Seats not only exist in structured formats, but also in lawn/pit areas. As such, users should be able to purchase tickets to either of these areas.

Reservations are distinct from actual purchases so as to allow users to confirm their seats, then know that they will still be available for them when they go to purchase them.

Additional modifiers like concession access, handicap seats, VIP areas, or backstage access were not implemented at this time. 

Due to time constraints this was just implemented as a simple REST server, however I do acknowledge that this isn't ideal for one of the key requirements, which is handling large amounts of users in a short timeframe.

The intended design solution to this would be a message based solution, where reservations requests are processed by another server (or multiple!) that then push to a message queue that processes them sequentially. This way, should something fail due to excessive traffic, the core server remains functional.

## Prerequisites

- Python 3.13 virtual environment or another supported Python 3 version 

## Run the Django server

From the `backend` directory, create a virtual environment:

```bash
python -m venv .venv
```

Activate the virtual environment:

```bash
source .venv/Scripts/activate
```

Install the required Python packages:

```bash
python -m pip install django djangorestframework
```

Apply database migrations:

```bash
python manage.py migrate
```

Start the development server:

```bash
python manage.py runserver
```

The API will normally be available at `http://127.0.0.1:8000/`.

## Using an endpoint

This project prefixes API routes with `/api/`. For example, list events with:

```bash
curl http://127.0.0.1:8000/api/events/
```

Check event availability with:

```bash
curl http://127.0.0.1:8000/api/events/1/availability/
```

Example reservation request:

```bash
curl -X POST http://127.0.0.1:8000/api/events/1/reserve/ \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": 1,
    "seat_ids": [1, 2],
    "lawn_areas": [
      {"id": 3, "spots": 4}
    ]
  }'
```

## Available endpoints

- `GET /api/events/` — list events
- `GET /api/events/{event_id}/availability/` — show available seats and lawn areas
- `POST /api/events/{event_id}/reserve/` — create a reservation
- `POST /api/events/{event_id}/purchase/` — purchase an existing reservation
- `POST /api/events/cleanup-reservations/` — delete reservations older than 15 minutes
- `DELETE /api/reservations/{reservation_id}/` — manually delete a reservation
- `GET /admin/` — Django administration interface


## Run tests

From the `backend` directory:

```bash
python manage.py test sytm
```
