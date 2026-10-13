from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from config.database import Base
from models.inventory import InventoryItem
from routes.inventory_routes import create_inventory_form


def test_inventory_form_post_creates_item_and_redirects():
	engine = create_engine("sqlite://")
	Base.metadata.create_all(bind=engine)
	with Session(engine) as db:
		response = create_inventory_form(
			name="Chicken",
			unit="kg",
			quantity=12.5,
			reorder_level=2.0,
			cost_per_unit=180.0,
			db=db,
			user={"role": "manager"},
		)
		item = db.query(InventoryItem).filter_by(name="Chicken").one()

		assert response.status_code == 303
		assert response.headers["location"] == "/inventory/?saved=1"
		assert item.unit == "kg"
		assert item.quantity == 12.5
		assert item.reorder_level == 2.0
		assert item.cost_per_unit == 180.0

	engine.dispose()
