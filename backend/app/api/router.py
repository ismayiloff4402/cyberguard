from fastapi import APIRouter

from app.api.routes import admin, billing, dashboard, domains, me, public, scans

api_router = APIRouter()
api_router.include_router(public.router, tags=["public"])
api_router.include_router(me.router, tags=["account"])
api_router.include_router(dashboard.router, tags=["dashboard"])
api_router.include_router(domains.router, tags=["domains"])
api_router.include_router(scans.router, tags=["scans"])
api_router.include_router(billing.router, tags=["billing"])
api_router.include_router(admin.router, tags=["admin"])
