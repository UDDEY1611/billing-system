"""
Role-aware General & Visitor Chatbot Service.

Handles:
1. Website Visitors (unauthenticated): general product/website info only.
2. Non-Admin Authenticated Roles (staff, manager, cashier, kitchen):
   operational POS/KDS usage help only, strictly blocking confidential
   sales, revenue, customer, payment, invoice, and analytics data.
"""

from __future__ import annotations

import re
from typing import Dict, List

VISITOR_SUGGESTIONS: List[Dict[str, str]] = [
    {"category": "About", "label": "What is UH Billing?", "prompt": "What is UH Billing System?"},
    {"category": "Features", "label": "Key features", "prompt": "What features are included?"},
    {"category": "Getting Started", "label": "How to register", "prompt": "How do I register my restaurant?"},
    {"category": "KDS", "label": "Kitchen Display", "prompt": "How does the Kitchen Display System work?"},
    {"category": "Access", "label": "How to log in", "prompt": "How do I log in?"},
]

STAFF_SUGGESTIONS: List[Dict[str, str]] = [
    {"category": "POS", "label": "Create a new bill", "prompt": "How do I create a new bill in POS?"},
    {"category": "KDS", "label": "Kitchen Display", "prompt": "How does the Kitchen Display work?"},
    {"category": "Tables", "label": "Dining tables", "prompt": "How do I manage dining tables?"},
    {"category": "Access", "label": "Report access", "prompt": "Why can't I access admin sales reports?"},
]

_RESTRICTED_KEYWORDS = (
    "total sales",
    "today's sales",
    "todays sales",
    "week's sales",
    "weeks sales",
    "month's sales",
    "months sales",
    "yesterday's sales",
    "yesterdays sales",
    "total revenue",
    "net revenue",
    "monthly revenue",
    "profit",
    "expense",
    "best-selling",
    "best selling",
    "sells the most",
    "low stock",
    "total customers",
    "customer registration",
    "pending payment",
    "completed payment",
    "payment summar",
    "unpaid invoice",
    "recent invoice",
    "search invoice",
    "business insight",
    "compare monthly",
    "compare today",
)


def _is_restricted_business_query(q_lower: str) -> bool:
    if any(kw in q_lower for kw in _RESTRICTED_KEYWORDS):
        return True
    # Catch direct asks for private numbers/records
    if re.search(r"\b(revenue|profit|sales report|unpaid|invoice\s*#|customer list|stock level)\b", q_lower):
        return True
    return False


def answer_visitor_query(question: str) -> Dict[str, str]:
    q = (question or "").strip()
    ql = q.lower()

    if not q:
        return {
            "intent": "visitor_empty",
            "period": "Public Info",
            "content": "Welcome to **UH Billing System**! Ask me about our POS features, Kitchen Display, or how to get started.",
        }

    if _is_restricted_business_query(ql):
        return {
            "intent": "visitor_restricted",
            "period": "Public Info",
            "content": (
                "Private billing, sales, revenue, customer, and inventory data is only available to authenticated **Admin** users.\n\n"
                "Please [log in](/login) with your Admin account to access the full AI Business Assistant, or ask me general questions about UH Billing System."
            ),
        }

    if any(k in ql for k in ("feature", "include", "what can", "capabilities", "service")):
        return {
            "intent": "visitor_features",
            "period": "Public Info",
            "content": (
                "**UH Billing System Features**\n"
                "- **Fast POS Billing:** Quick item selection, tax/discount calculation, and thermal/Bluetooth receipt printing.\n"
                "- **Kitchen Display System (KDS):** Real-time order routing to the kitchen screen.\n"
                "- **Tables & Orders:** Dine-in table tracking and takeaway/parcel billing.\n"
                "- **Inventory & Menu:** Stock tracking, categories, and menu management.\n"
                "- **Admin AI & Reports:** Role-protected financial analytics exclusively for Admins."
            ),
        }

    if any(k in ql for k in ("register", "sign up", "signup", "create account", "get started", "trial")):
        return {
            "intent": "visitor_register",
            "period": "Public Info",
            "content": (
                "**Getting Started**\n"
                "1. Visit the [Registration page](/register) to create your restaurant workspace.\n"
                "2. Complete the quick setup wizard for taxes, tables, and menu items.\n"
                "3. Add staff roles (Manager, Cashier, Staff, Kitchen) from **Settings**."
            ),
        }

    if any(k in ql for k in ("login", "log in", "sign in", "password", "access")):
        return {
            "intent": "visitor_login",
            "period": "Public Info",
            "content": (
                "**Logging In**\n"
                "- Go to the [Login page](/login) and enter your username/email and password.\n"
                "- If you forgot your password, use the [Forgot Password](/forgot-password) link on the login screen."
            ),
        }

    if any(k in ql for k in ("kitchen", "kds")):
        return {
            "intent": "visitor_kds",
            "period": "Public Info",
            "content": (
                "**Kitchen Display System (KDS)**\n"
                "Orders placed at the POS terminal appear live on the Kitchen Display screen so kitchen staff can track preparation status in real time."
            ),
        }

    if any(k in ql for k in ("what is", "about", "uh billing", "pos", "hello", "hi", "hey")):
        return {
            "intent": "visitor_about",
            "period": "Public Info",
            "content": (
                "**UH Billing System** is a modern restaurant & quick-service POS platform designed for fast billing, "
                "live Kitchen Display coordination, table management, and multi-device support on desktop, tablet, and mobile."
            ),
        }

    return {
        "intent": "visitor_general",
        "period": "Public Info",
        "content": (
            "I can help with general questions about **UH Billing System**, our **POS & KDS features**, "
            "or how to **register and log in**.\n\n"
            "For private sales, revenue, or billing reports, please sign in with an **Admin** account."
        ),
    }


def answer_staff_general_query(question: str, role: str) -> Dict[str, str]:
    q = (question or "").strip()
    ql = q.lower()
    role_label = (role or "staff").strip().capitalize()

    if not q:
        return {
            "intent": "staff_empty",
            "period": f"{role_label} Help",
            "content": "Ask me how to use the POS terminal, Kitchen Display, Orders, or Dining Tables.",
        }

    if _is_restricted_business_query(ql) or "admin" in ql or "report" in ql:
        return {
            "intent": "staff_restricted",
            "period": f"{role_label} Access",
            "content": (
                f"**Access Restricted ({role_label} Role)**\n\n"
                "Confidential business reports—including sales totals, revenue, profit, customer records, "
                "payment summaries, and admin analytics—are exclusively available to **Admin** users."
            ),
        }

    if any(k in ql for k in ("bill", "pos", "checkout", "new order", "create")):
        return {
            "intent": "staff_pos_help",
            "period": f"{role_label} Help",
            "content": (
                "**Creating a Bill in POS**\n"
                "1. Open **POS Terminal** from the sidebar or top bar.\n"
                "2. Tap menu items to add them to the cart and select Dine-In or Parcel.\n"
                "3. Choose the payment method and click **Complete & Print Bill**."
            ),
        }

    if any(k in ql for k in ("kitchen", "kds")):
        return {
            "intent": "staff_kds_help",
            "period": f"{role_label} Help",
            "content": (
                "**Using Kitchen Display (KDS)**\n"
                "Open **Kitchen Display** from the sidebar to view incoming orders in real time and update their preparation status."
            ),
        }

    if any(k in ql for k in ("table", "dining")):
        return {
            "intent": "staff_table_help",
            "period": f"{role_label} Help",
            "content": (
                "**Managing Dining Tables**\n"
                "Use **Dining Tables** in the sidebar to check available vs. occupied tables and link orders to a table."
            ),
        }

    return {
        "intent": "staff_general",
        "period": f"{role_label} Help",
        "content": (
            f"You are signed in as **{role_label}**. I can help with general POS navigation "
            "(creating bills, Kitchen Display, dining tables, and orders).\n\n"
            "Note: Financial analytics and admin business reports are restricted to **Admin** accounts."
        ),
    }
