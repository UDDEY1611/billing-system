from sqlalchemy.orm import Session

from models.inventory import InventoryItem


def low_stock_and_reorder(db: Session, tenant_id: str) -> dict:
    items = db.query(InventoryItem).filter(InventoryItem.tenant_id == tenant_id).all()
    alerts = []
    for item in items:
        quantity = float(item.quantity or 0.0)
        reorder = float(item.reorder_level or 0.0)
        if quantity <= reorder:
            alerts.append({
                "inventory_item_id": item.id,
                "name": item.name,
                "quantity": quantity,
                "reorder_level": reorder,
                "unit": item.unit,
                "suggested_reorder_quantity": round(max(reorder * 2 - quantity, 0.0), 2),
            })
    return {
        "tenant_id": tenant_id,
        "low_stock_count": len(alerts),
        "items": alerts,
    }
