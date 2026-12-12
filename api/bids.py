"""Vista Bids dashboard API: discovered opportunities and per-user review status.

Internal to Vista: on the server every route requires an admin (Vista staff),
on top of the app-level Clerk session check; CNStruct customers never see it.
Local dev (no CLERK_DOMAIN) has auth disabled like the rest of the API, and its
decisions are stored under the user id "local".

Read-only over discovery data (written by the leads worker); the only write is
the caller's own review status.
"""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from api import auth, db

router = APIRouter(prefix="/api/bids", tags=["vista-bids"])
LOCAL_USER = "local"


def vista_staff(request: Request, user: Optional[str] = Depends(auth.require_user)) -> str:
    if not auth.CLERK_DOMAIN:
        return LOCAL_USER                       # local dev: auth disabled app-wide
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    auth.require_admin(request, user)           # 403 unless Vista staff
    return user


def _need_db():
    if not db.HAS_DB:
        raise HTTPException(status_code=503, detail="Vista Bids needs the Postgres database "
                                                    "(set DATABASE_URL and run the leads worker).")


class ReviewRequest(BaseModel):
    status: Literal["new", "reviewed", "interested", "not_interested"]


@router.get("/opportunities")
def list_opportunities(review: str = "all", county: Optional[str] = None,
                       sort: Literal["value", "relevance", "deadline", "distance"] = "value",
                       zip_code: Optional[str] = Query(None, alias="zip"),
                       radius_miles: Optional[float] = None,
                       include_unknown_location: bool = True,
                       relevance: Literal["all", "exclude_unrelated", "confirmed", "likely",
                                          "unknown", "low", "excluded"] = "all",
                       user: str = Depends(vista_staff)):
    """Vista's discovered opportunities.

    `zip` + `radius_miles` filter by distance from that ZIP. A lead whose
    location the sources never published has no distance; it is kept unless
    include_unknown_location=false, so a radius never hides a lead by
    pretending it is far away.
    """
    from leads import config as cfg, dashboard, geo
    _need_db()
    if review not in ("all", *dashboard.REVIEW_STATUSES):
        raise HTTPException(status_code=422, detail="unknown review filter")
    if radius_miles is not None and not 0 < radius_miles <= 500:
        raise HTTPException(status_code=422, detail="radius_miles must be between 0 and 500")
    origin = None
    if zip_code:
        try:
            origin = geo.origin(zip_code)
        except geo.UnknownZip as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    elif radius_miles is not None or sort == "distance":
        raise HTTPException(status_code=422,
                            detail="a zip is required to filter or sort by distance")
    with db._conn() as c:
        views = [dashboard.build(l) for l in dashboard.fetch(c, user)]
        collected = dashboard.last_collected(c)
    counties = sorted({part.strip() for v in views if v["county"] for part in v["county"].split(",")})
    selected = dashboard.select(views, review, county, sort, origin, radius_miles,
                                include_unknown_location, relevance)
    conf = cfg.get()
    return {"opportunities": selected, "counts": dashboard.counts(views), "counties": counties,
            "origin": {"zip": origin.zip, "label": origin.label} if origin else None,
            "default_origin_zip": conf.origin_zip, "default_radius_miles": conf.radius_miles,
            "last_collected_at": collected}


@router.get("/opportunities/{lead_id}")
def get_opportunity(lead_id: int, user: str = Depends(vista_staff)):
    from leads import dashboard
    _need_db()
    with db._conn() as c:
        rows = dashboard.fetch(c, user, lead_id)
    if not rows:
        raise HTTPException(status_code=404, detail="opportunity not found")
    view = dashboard.build(rows[0])
    view["source_facts"] = [{"platform": s["platform"], "facts": s["facts"]} for s in rows[0]["sources"]]
    view["events"] = [{"kind": e["kind"], "created_at": e["created_at"].isoformat()} for e in rows[0]["events"]]
    return view


@router.put("/opportunities/{lead_id}/review")
def set_review(lead_id: int, req: ReviewRequest, user: str = Depends(vista_staff)):
    from leads import dashboard
    _need_db()
    with db._conn() as c:
        if not dashboard.set_review(c, user, lead_id, req.status):
            raise HTTPException(status_code=404, detail="opportunity not found")
    return {"id": lead_id, "review": req.status}
