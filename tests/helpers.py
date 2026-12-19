from rest_framework.test import APIClient


def client_for(user):
    c = APIClient()
    c.force_authenticate(user=user)
    return c
