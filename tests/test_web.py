import pytest
from django.contrib.staticfiles import finders

pytestmark = pytest.mark.django_db


def test_frontend_page_loads(client):
    r = client.get("/app/")
    assert r.status_code == 200
    body = r.content.decode()
    assert "Leave Management" in body
    assert "web/app.js" in body


def test_frontend_static_files_exist():
    assert finders.find("web/app.js")
    assert finders.find("web/style.css")
