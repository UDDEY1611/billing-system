from sqlalchemy.orm import Session

from ai.sales_assistant import sales_assistant


def ai_sales_report(db: Session, tenant_id: str) -> dict:
    assistant = sales_assistant(db, tenant_id)
    summary = assistant["summary"]
    return {
        "tenant_id": tenant_id,
        "title": "Restaurant Sales Summary",
        "summary": (
            f"Revenue: {summary['total_revenue']:.2f}; "
            f"Bills: {summary['total_bills']}; "
            f"Average order value: {summary['avg_order']:.2f}."
        ),
        "insights": assistant["insights"],
        "top_items": assistant["top_items"],
        "disclaimer": "Summary is generated only from persisted tenant sales data.",
    }
