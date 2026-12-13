from sqlalchemy.orm import Session

from services.report_service import dashboard_summary, top_items


def sales_assistant(db: Session, tenant_id: str) -> dict:
    summary = dashboard_summary(db, tenant_id=tenant_id)
    top = top_items(db, limit=5, tenant_id=tenant_id)
    insights = []

    if not summary["total_bills"]:
        insights.append("No billed sales are available for the selected period.")
    else:
        insights.append(
            f"{summary['total_bills']} bills generated {summary['total_revenue']:.2f} in total revenue."
        )
        insights.append(
            f"The average order value is {summary['avg_order']:.2f}."
        )

    if top:
        insights.append(
            f"Top-selling item is {top[0]['name']} with {top[0]['quantity']} units sold."
        )

    return {
        "tenant_id": tenant_id,
        "summary": summary,
        "top_items": top,
        "insights": insights,
        "source": "database",
    }
