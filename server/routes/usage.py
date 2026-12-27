"""Addresses of the usage page. Plain functions: FastAPI runs them on side threads."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse

from usage_common import UnknownPeriod
from usage_service import UsageService

log = logging.getLogger("naota.usage")


def build_usage_router(service: UsageService) -> APIRouter:
    router = APIRouter()

    def answer(period: str, refresh: int, compute):
        if refresh:
            service.scanner.refresh()
        try:
            return compute()
        except UnknownPeriod:
            text = service.host.pick(f"Không có kỳ này: {period[:40]}", f"Unknown period: {period[:40]}")
            return JSONResponse({"error": text}, status_code=400)

    @router.get("/usage/summary")
    def summary(period: str = "this_month", provider: str = "", project: str = "", refresh: int = 1):
        return answer(period, refresh, lambda: service.reports.summary(period, provider, project))

    @router.get("/usage/insights")
    def insights(period: str = "this_month", refresh: int = 0):
        def compute() -> dict:
            items = service.reports.insights(period)
            try:
                extra = service.host.extra_insight(period)
            except Exception as error:
                log.warning("extra insight missing: %s", type(error).__name__)
                extra = None
            return {"items": items + ([extra] if extra else [])}
        return answer(period, refresh, compute)

    @router.get("/usage/theo-gio")
    def by_hour():
        return service.reports.by_hour(service.money.settings()["tran_5h"])

    @router.post("/usage/refresh")
    def refresh_index():
        return service.scanner.refresh()

    @router.get("/usage/tong-quan")
    def overview(period: str = "this_month", brain: str = "brain", refresh: int = 0):
        return answer(period, refresh, lambda: service.money.overview(period, brain))

    @router.post("/usage/ngan-sach")
    def save_budget(plan_price: str = Form("", alias="gia_goi_thang_usd"),
                    monthly_cap: str = Form("", alias="ngan_sach_thang_usd"),
                    window_cap: str = Form("", alias="tran_5h"), auto_brake: str = Form("", alias="tu_phanh"),
                    weekly_report: str = Form("", alias="bao_cao_tuan")):
        try:
            return service.money.save({
                "gia_goi_thang_usd": plan_price, "ngan_sach_thang_usd": monthly_cap,
                "tran_5h": window_cap, "tu_phanh": auto_brake, "bao_cao_tuan": weekly_report})
        except Exception as error:
            log.warning("budget not saved: %s", type(error).__name__)
            return {"ok": False, "error": service.host.pick("không ghi được cài đặt.", "settings could not be written.")}

    @router.get("/usage/bao-cao")
    def letter(period: str = "this_week"):
        return {"text": service.letter.text(period)}

    return router
