from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from config.database import Base
from models.restaurant import Restaurant
from routes.settings_routes import update_settings_form


def test_settings_form_updates_displayed_values_and_preserves_other_fields():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine, tables=[Restaurant.__table__])
    with Session(engine) as db:
        restaurant = Restaurant(
            name="Old Name",
            tagline="Keep this tagline",
            email="keep@example.com",
            service_charge_percent=3.0,
        )
        db.add(restaurant)
        db.commit()

        response = update_settings_form(
            name="New Name",
            phone="1234567890",
            address="New address",
            gst_number="GST-123",
            tax_percent=8.5,
            db=db,
            user={"role": "manager"},
        )
        db.refresh(restaurant)

        assert response.status_code == 303
        assert response.headers["location"] == "/settings/?saved=1"
        assert restaurant.name == "New Name"
        assert restaurant.phone == "1234567890"
        assert restaurant.address == "New address"
        assert restaurant.gst_number == "GST-123"
        assert restaurant.tax_percent == 8.5
        assert restaurant.tagline == "Keep this tagline"
        assert restaurant.email == "keep@example.com"
        assert restaurant.service_charge_percent == 3.0

    engine.dispose()