import re
from datetime import datetime
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select

from ..catalog.service import list_products, update_product
from ..db import (forecasts_t, load_orders, load_predictability, load_segments, load_stock, read_rows,
                  weekly_t)
from ..errors import Invalid, NotFound
from ..exports import (CSV_MIME, ORDER_COLUMNS, SEGMENT_COLUMNS, XLSX_MIME, slugify, to_csv_bytes,
                       to_xlsx_bytes)
from ..forecasting.predictability import ADI_CUTOFF, CATEGORIES, CV2_CUTOFF, LABELS
from ..jobs import job_history
from ..pipeline import refresh_orders
from ..plans import cap_horizon, get_org_plan, require
from ..replenishment.policy import STATUS_ORDER
from ..reports import load_report
from ..segmentation.rfm import NAMES_K4
from ..stock import import_stock_file, set_stock_item
from .util import records

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls"}
MAX_UPLOAD_MB = 100


class ProductUpdate(BaseModel):
    lead_time_weeks: float | None = None
    service_level: float | None = None


class StockUpdate(BaseModel):
    on_hand: float
    on_order: float = 0.0


def build_data_router(engine, settings, auth, runner) -> APIRouter:
    router = APIRouter(tags=["Données"])
    upload_root = Path(settings.upload_dir)

    def need(df: pd.DataFrame, hint: str) -> pd.DataFrame:
        if df.empty:
            raise NotFound(hint)
        return df

    def export_response(df, columns, basename, fmt, sheet) -> Response:
        if fmt == "csv":
            content, mime = to_csv_bytes(df, columns), CSV_MIME
        else:
            content, mime = to_xlsx_bytes(df, columns, sheet), XLSX_MIME
        return Response(content, media_type=mime,
                        headers={"Content-Disposition": f'attachment; filename="{basename}.{fmt}"'})

    def orders_df(org_id: int) -> pd.DataFrame:
        df = need(load_orders(engine, org_id), "Aucune proposition calculée : lancez un recalcul.")
        df["status"] = pd.Categorical(df["status"], categories=STATUS_ORDER, ordered=True)
        df = df.sort_values(["status", "order_qty"], ascending=[True, False]).reset_index(drop=True)
        return df.assign(status=df["status"].astype(str))

    def segments_df(org_id: int) -> pd.DataFrame:
        df = need(load_segments(engine, org_id), "Aucun segment calculé : lancez un recalcul (plan Pro).")
        order = [s for s in NAMES_K4 if s in set(df["segment"])] + sorted(set(df["segment"]) - set(NAMES_K4))
        df["segment"] = pd.Categorical(df["segment"], categories=order, ordered=True)
        return df.sort_values(["segment", "monetary"], ascending=[True, False]).reset_index(drop=True)

    def save_upload(file_bytes: bytes, name: str, org_id: int, prefix: str = "") -> Path:
        folder = upload_root / f"org_{org_id}"
        folder.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name) or "fichier"
        path = folder / f"{datetime.now():%Y%m%d_%H%M%S}_{prefix}{safe}"
        path.write_bytes(file_bytes)
        return path

    async def read_upload(file: UploadFile) -> tuple[bytes, str]:
        name = Path(file.filename or "").name
        if Path(name).suffix.lower() not in ALLOWED_EXTENSIONS:
            raise HTTPException(400, "Format non supporté : envoyez un fichier CSV ou Excel (.xlsx).")
        content = await file.read()
        if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(413, f"Fichier trop volumineux (maximum {MAX_UPLOAD_MB} Mo).")
        return content, name

    # ---------- import, qualité, tâches ----------
    @router.post("/imports", status_code=202)
    async def import_file(file: UploadFile, mode: str = Form("replace"), ctx=Depends(auth.requires("manage_data"))):
        if mode not in ("replace", "append"):
            raise Invalid("Mode d'import invalide : « replace » (remplacer) ou « append » (ajouter).")
        content, name = await read_upload(file)
        path = save_upload(content, name, ctx.org_id)
        job_id = runner.submit(ctx.org_id, "import", {"path": str(path), "mode": mode})
        return {"status": "accepted", "file": name, "job_id": job_id, "mode": mode,
                "message": "Import lancé en arrière-plan. Suivez-le dans GET /jobs."}

    @router.get("/quality")
    def quality(ctx=Depends(auth.requires("read_quality"))):
        rep = load_report(engine, "last_import", ctx.org_id)
        if rep is None:
            raise NotFound("Aucun import effectué pour l'instant.")
        return rep

    @router.get("/jobs")
    def jobs(limit: int = Query(10, ge=1, le=100), ctx=Depends(auth.requires("read_jobs"))):
        return records(job_history(engine, ctx.org_id, limit))

    @router.post("/recompute", status_code=202)
    def recompute(ctx=Depends(auth.requires("manage_data"))):
        return {"status": "accepted", "job_id": runner.submit(ctx.org_id, "recalc"),
                "message": "Recalcul lancé en arrière-plan."}

    # ---------- catalogue ----------
    @router.get("/products")
    def products(search: str = "", analysed_only: bool = False, limit: int = Query(50, ge=1, le=500),
                 offset: int = Query(0, ge=0), ctx=Depends(auth.requires("read_catalog"))):
        df = list_products(engine, ctx.org_id)
        if analysed_only:
            with engine.connect() as conn:
                done = pd.Series(conn.execute(select(forecasts_t.c.sku).where(
                    forecasts_t.c.org_id == ctx.org_id).distinct()).scalars().all(), dtype=str)
            df = df[df["sku"].isin(done)]
        if search:
            mask = (df["sku"].str.contains(search, case=False, regex=False)
                    | df["description"].fillna("").str.contains(search, case=False, regex=False))
            df = df[mask]
        return {"total": len(df), "items": records(df.iloc[offset:offset + limit])}

    @router.patch("/products/{sku}")
    def patch_product(sku: str, body: ProductUpdate, ctx=Depends(auth.requires("manage_data"))):
        if body.lead_time_weeks is None and body.service_level is None:
            raise Invalid("Aucune valeur à modifier.")
        try:
            update_product(engine, sku, body.lead_time_weeks, body.service_level, ctx.org_id)
        except KeyError:
            raise NotFound(f"Produit inconnu : {sku}")
        except ValueError as exc:
            raise Invalid(str(exc))
        refresh_orders(engine, ctx.org_id)                  # les commandes tiennent compte du nouveau réglage
        df = list_products(engine, ctx.org_id)
        return records(df[df["sku"] == sku])[0]

    # ---------- prévisions ----------
    @router.get("/forecast/{sku}")
    def forecast(sku: str, weeks: int | None = Query(None, ge=1, le=52),
                 history_weeks: int = Query(26, ge=0, le=200), ctx=Depends(auth.requires("read_forecast"))):
        plan = get_org_plan(engine, ctx.org_id)
        prod = list_products(engine, ctx.org_id)
        prod = prod[prod["sku"] == sku]
        if prod.empty:
            raise NotFound(f"Produit inconnu : {sku}")
        fc = read_rows(engine, forecasts_t, ctx.org_id, forecasts_t.c.sku == sku, order_by=[forecasts_t.c.week])
        if fc.empty:
            raise HTTPException(403, f"Ce produit n'est pas dans les {plan.max_products} produits "
                                     f"analysés par votre plan {plan.name}.")
        horizon = cap_horizon(plan, weeks) if weeks else min(len(fc), plan.max_horizon_weeks)
        fc = fc.head(horizon)
        hist = read_rows(engine, weekly_t, ctx.org_id, weekly_t.c.sku == sku, order_by=[weekly_t.c.week.desc()],
                         limit=history_weeks).iloc[::-1][["week", "quantity"]]
        pred = load_predictability(engine, ctx.org_id)
        pred = pred[pred["sku"] == sku]
        return {"sku": sku, "description": prod.iloc[0]["description"], "plan": plan.name,
                "horizon_weeks": len(fc), "model": fc.iloc[0]["model"], "sigma": float(fc.iloc[0]["sigma"]),
                "predictability": records(pred)[0] if len(pred) else None,
                "history": records(hist), "forecast": records(fc[["week", "forecast", "lower", "upper"]])}

    @router.get("/predictability")
    def predictability(label: str | None = None, category: str | None = None, search: str = "",
                       sort: str = Query("wape", pattern="^(wape|sku)$"), limit: int = Query(50, ge=1, le=500),
                       offset: int = Query(0, ge=0), ctx=Depends(auth.requires("read_predictability"))):
        df = need(load_predictability(engine, ctx.org_id), "Aucune analyse de prévisibilité : lancez un recalcul.")
        prod = list_products(engine, ctx.org_id)[["sku", "description"]]
        df = df.merge(prod, on="sku", how="left")
        if label:
            df = df[df["label"] == label]
        if category:
            df = df[df["category"] == category]
        if search:
            df = df[df["sku"].str.contains(search, case=False, regex=False)
                    | df["description"].fillna("").str.contains(search, case=False, regex=False)]
        df = df.sort_values("sku" if sort == "sku" else "wape", ascending=True, na_position="last")
        return {"total": len(df), "items": records(df.iloc[offset:offset + limit])}

    @router.get("/predictability/summary")
    def predictability_summary(ctx=Depends(auth.requires("read_predictability"))):
        df = need(load_predictability(engine, ctx.org_id), "Aucune analyse de prévisibilité : lancez un recalcul.")
        sample = df if len(df) <= 1500 else df.sample(1500, random_state=0)
        return {"total": len(df),
                "labels": {l: int((df["label"] == l).sum()) for l in LABELS},
                "categories": {CATEGORIES[c]: int((df["category"] == c).sum()) for c in CATEGORIES},
                "thresholds": {"adi": ADI_CUTOFF, "cv2": CV2_CUTOFF},
                "points": records(sample[["sku", "adi", "cv2", "label"]].assign(
                    adi=lambda d: d["adi"].clip(upper=12)))}

    # ---------- stock ----------
    @router.get("/stock")
    def stock(search: str = "", limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0),
              only_missing: bool = False, ctx=Depends(auth.requires("read_orders"))):
        prod = list_products(engine, ctx.org_id)[["sku", "description"]]
        st = load_stock(engine, ctx.org_id)
        df = prod.merge(st, on="sku", how="left")
        known = int(df["on_hand"].notna().sum())
        if only_missing:
            df = df[df["on_hand"].isna()]
        if search:
            df = df[df["sku"].str.contains(search, case=False, regex=False)
                    | df["description"].fillna("").str.contains(search, case=False, regex=False)]
        return {"total": len(df), "renseignes": known, "produits": len(prod),
                "items": records(df.iloc[offset:offset + limit])}

    @router.post("/stock/import")
    async def stock_import(file: UploadFile, mode: str = Form("update"), ctx=Depends(auth.requires("manage_data"))):
        if mode not in ("update", "replace"):
            raise Invalid("Mode invalide : « update » (mettre à jour) ou « replace » (remplacer).")
        content, name = await read_upload(file)
        path = save_upload(content, name, ctx.org_id, prefix="stock_")
        try:
            report = import_stock_file(engine, path, ctx.org_id, mode)
        finally:
            path.unlink(missing_ok=True)
        return {**report, "commandes_recalculees": refresh_orders(engine, ctx.org_id)}

    @router.put("/stock/{sku}")
    def stock_set(sku: str, body: StockUpdate, ctx=Depends(auth.requires("manage_data"))):
        item = set_stock_item(engine, sku, body.on_hand, body.on_order, ctx.org_id)
        return {**item, "commandes_recalculees": refresh_orders(engine, ctx.org_id)}

    # ---------- commandes (Pro) ----------
    @router.get("/orders")
    def orders(status: str | None = None, limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0),
               ctx=Depends(auth.requires("read_orders"))):
        require(get_org_plan(engine, ctx.org_id), "order_proposals")
        if status is not None and status not in STATUS_ORDER:
            raise Invalid(f"Statut inconnu. Valeurs possibles : {', '.join(STATUS_ORDER)}")
        df = orders_df(ctx.org_id)
        counts = df["status"].value_counts().to_dict()
        if status:
            df = df[df["status"] == status]
        return {"total": len(df), "status_counts": counts, "items": records(df.iloc[offset:offset + limit])}

    @router.get("/orders/{sku}")
    def order_detail(sku: str, ctx=Depends(auth.requires("read_orders"))):
        require(get_org_plan(engine, ctx.org_id), "order_proposals")
        df = orders_df(ctx.org_id)
        df = df[df["sku"] == sku]
        if df.empty:
            raise NotFound(f"Aucune proposition pour le produit {sku}.")
        return records(df)[0]

    # ---------- segments (Pro) ----------
    @router.get("/segments/profile")
    def segment_profile(ctx=Depends(auth.requires("read_segments"))):
        require(get_org_plan(engine, ctx.org_id), "segmentation")
        df = segments_df(ctx.org_id)
        g = df.groupby("segment", observed=True)
        prof = pd.DataFrame({"clients": g.size(), "recence_moy_jours": g["recency"].mean().round(0),
                             "frequence_moy": g["frequency"].mean().round(1),
                             "montant_moy": g["monetary"].mean().round(0),
                             "montant_total": g["monetary"].sum().round(0)})
        prof["part_du_ca_pct"] = (100 * prof["montant_total"] / prof["montant_total"].sum()).round(1)
        prof["action"] = g["action"].first()
        return records(prof.reset_index().assign(segment=lambda d: d["segment"].astype(str)))

    @router.get("/segments")
    def segments(segment: str | None = None, limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0),
                 ctx=Depends(auth.requires("read_segments"))):
        require(get_org_plan(engine, ctx.org_id), "segmentation")
        df = segments_df(ctx.org_id)
        if segment:
            df = df[df["segment"] == segment]
        return {"total": len(df), "items": records(df.assign(segment=df["segment"].astype(str))
                                                    .iloc[offset:offset + limit])}

    # ---------- exports (Pro) : Excel par défaut, CSV (« ; ») en option ----------
    fmt_param = Query("xlsx", pattern="^(xlsx|csv)$", description="xlsx (Excel) ou csv")

    @router.get("/export/orders")
    def export_orders(format: str = fmt_param, ctx=Depends(auth.requires("export_orders"))):
        plan = get_org_plan(engine, ctx.org_id)
        require(plan, "export")
        require(plan, "order_proposals")
        return export_response(orders_df(ctx.org_id), ORDER_COLUMNS, "propositions_commande", format,
                               "Propositions de commande")

    @router.get("/export/segments")
    def export_segment_list(segment: str | None = None, format: str = fmt_param,
                            ctx=Depends(auth.requires("export_segments"))):
        plan = get_org_plan(engine, ctx.org_id)
        require(plan, "export")
        require(plan, "segmentation")
        df = segments_df(ctx.org_id)
        if segment:
            df = df[df["segment"] == segment]
            if df.empty:
                raise NotFound(f"Segment inconnu ou vide : {segment}")
        name = f"segment_{slugify(segment)}" if segment else "tous_les_clients"
        return export_response(df.assign(segment=df["segment"].astype(str)), SEGMENT_COLUMNS, name, format,
                               segment or "Tous les clients")

    return router
