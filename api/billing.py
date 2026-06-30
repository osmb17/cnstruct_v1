"""Stripe self-serve subscriptions for CNSTRUCT.

Active only when STRIPE_SECRET_KEY + STRIPE_PRICE_ID are set (the server). The
subscriptions table in Neon is the source of truth for a user's plan; this module
only writes to it from Stripe-verified webhook events, never from the client.

Flow:
  1. A signed-in user hits /api/billing/checkout -> Stripe Checkout (subscription).
  2. Stripe redirects back; Stripe also calls /api/stripe/webhook.
  3. The webhook (signature-verified) upserts the user's plan to 'pro'.
  4. require_plan reads that plan on every protected request.
"""
from __future__ import annotations

import datetime
import os

STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "").strip()
STRIPE_PRICE_ID = os.environ.get("STRIPE_PRICE_ID", "").strip()
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()
# Where Stripe sends the user back after checkout / portal.
APP_URL = (os.environ.get("APP_URL", "").strip()
           or os.environ.get("CNSTRUCT_CORS_ORIGINS", "").split(",")[0].strip()
           or "https://cnstruct-v1-cj3v.vercel.app")

ENABLED = bool(STRIPE_SECRET_KEY and STRIPE_PRICE_ID)


def _stripe():
    import stripe
    stripe.api_key = STRIPE_SECRET_KEY
    return stripe


def create_checkout_session(user_id: str) -> str:
    """Create a subscription Checkout Session for the user; return its URL."""
    from api import db
    stripe = _stripe()
    existing = db.get_subscription(user_id)
    kwargs = dict(
        mode="subscription",
        line_items=[{"price": STRIPE_PRICE_ID, "quantity": 1}],
        client_reference_id=user_id,
        metadata={"clerk_user_id": user_id},
        success_url=f"{APP_URL}/?checkout=success",
        cancel_url=f"{APP_URL}/?checkout=cancel",
        allow_promotion_codes=True,
    )
    if existing and existing.get("stripe_customer_id"):
        kwargs["customer"] = existing["stripe_customer_id"]
    return _stripe().checkout.Session.create(**kwargs).url


def create_portal_session(user_id: str) -> str | None:
    """Create a billing-portal session so the user can manage/cancel. None if no customer."""
    from api import db
    existing = db.get_subscription(user_id)
    customer = existing.get("stripe_customer_id") if existing else None
    if not customer:
        return None
    stripe = _stripe()
    return stripe.billing_portal.Session.create(customer=customer, return_url=f"{APP_URL}/").url


def handle_event(payload: bytes, sig_header: str) -> str:
    """Verify and apply a Stripe webhook event. Idempotent (upsert to truth)."""
    from api import db
    stripe = _stripe()
    event = stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)
    etype = event["type"]
    obj = event["data"]["object"]

    if etype == "checkout.session.completed":
        uid = obj.get("client_reference_id") or (obj.get("metadata") or {}).get("clerk_user_id")
        if uid:
            db.set_plan(uid, "pro", status="active",
                        stripe_customer_id=obj.get("customer"),
                        stripe_subscription_id=obj.get("subscription"))
    elif etype in ("customer.subscription.created",
                   "customer.subscription.updated",
                   "customer.subscription.deleted"):
        status = obj.get("status", "")
        plan = "pro" if status in ("active", "trialing") else "free"
        cpe = obj.get("current_period_end")
        cpe_dt = (datetime.datetime.fromtimestamp(cpe, datetime.timezone.utc)
                  if cpe else None)
        db.set_subscription_by_customer(obj.get("customer"), plan, status, cpe_dt)

    return etype
