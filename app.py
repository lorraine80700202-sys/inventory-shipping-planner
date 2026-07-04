from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
import json
import re

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st


STATE_PATH = Path(__file__).parent / "data" / "app_state.json"


st.set_page_config(
    page_title="库存发货规划",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)


st.markdown(
    """
    <style>
        .block-container { padding-top: 1.4rem; }
        .main-title {
            font-size: 2rem;
            font-weight: 800;
            color: #17202a;
            margin-bottom: 0.25rem;
        }
        .subtle {
            color: #5f6b7a;
            font-size: 0.96rem;
        }
        div[data-testid="stMetric"] {
            background: #ffffff;
            border: 1px solid #e4e7ec;
            border-radius: 8px;
            padding: 0.9rem;
        }
        div[data-testid="stMetricValue"] {
            color: #1b5e7a;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


DEFAULT_DAILY_ORDERS = [
    (9, 5, 2, 1),
    (11, 6, 2, 1),
    (10, 7, 3, 1),
    (12, 6, 3, 2),
    (13, 7, 3, 1),
    (14, 8, 3, 2),
    (13, 8, 4, 1),
    (15, 8, 4, 2),
    (16, 9, 4, 2),
    (15, 10, 4, 2),
    (17, 9, 5, 2),
    (18, 10, 5, 2),
    (17, 11, 5, 2),
    (19, 10, 6, 2),
    (20, 11, 6, 3),
]


@dataclass
class ShipmentAdvice:
    mode: str
    quantity: int
    arrival_date: date
    note: str


def build_default_sales(days: int = 30) -> pd.DataFrame:
    end = date.today() - timedelta(days=1)
    dates = [end - timedelta(days=i) for i in range(days - 1, -1, -1)]
    rows = []
    for idx, current_date in enumerate(dates):
        orders = DEFAULT_DAILY_ORDERS[idx % len(DEFAULT_DAILY_ORDERS)]
        rows.extend(
            [
                {"日期": current_date, "销售SKU": "JEB-124*3", "销量": orders[0]},
                {"日期": current_date, "销售SKU": "JEB-124*5", "销量": orders[1]},
                {"日期": current_date, "销售SKU": "JEB-124*10", "销量": orders[2]},
                {"日期": current_date, "销售SKU": "JEB-124*20", "销量": orders[3]},
            ]
        )
    return pd.DataFrame(rows)


def build_default_mapping() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"销售SKU": "JEB-124*3", "基础产品": "JEB-124", "单位倍率": 3},
            {"销售SKU": "JEB-124*5", "基础产品": "JEB-124", "单位倍率": 5},
            {"销售SKU": "JEB-124*10", "基础产品": "JEB-124", "单位倍率": 10},
            {"销售SKU": "JEB-124*20", "基础产品": "JEB-124", "单位倍率": 20},
        ]
    )


def infer_mapping_from_sales(sales_lines: pd.DataFrame) -> pd.DataFrame:
    if sales_lines.empty or "销售SKU" not in sales_lines.columns:
        return build_default_mapping()

    rows = []
    for sku in sorted(sales_lines["销售SKU"].dropna().astype(str).str.strip().unique()):
        multiplier = 1
        base_product = sku
        first_component = sku.split("+", 1)[0].strip()
        match = re.match(r"^(?P<base>.+?)(?:\s*[\*xX×]\s*)(?P<qty>\d+(?:\.\d+)?)$", first_component)
        if match:
            base_product = match.group("base").strip()
            multiplier = float(match.group("qty"))
        elif first_component:
            base_product = first_component

        if float(multiplier).is_integer():
            multiplier = int(multiplier)

        rows.append({"销售SKU": sku, "基础产品": base_product, "单位倍率": multiplier})

    return pd.DataFrame(rows)


def build_default_official_stock(mapping: pd.DataFrame | None = None) -> pd.DataFrame:
    if mapping is not None and not mapping.empty and "销售SKU" in mapping.columns:
        defaults = {
            "JEB-124*3": 800,
            "JEB-124*5": 700,
            "JEB-124*10": 400,
            "JEB-124*20": 180,
        }
        return pd.DataFrame(
            [
                {"销售SKU": sku, "官方仓库存": defaults.get(str(sku), 0)}
                for sku in sorted(mapping["销售SKU"].dropna().astype(str).unique())
            ]
        )

    return pd.DataFrame(
        [
            {"销售SKU": "JEB-124*3", "官方仓库存": 800},
            {"销售SKU": "JEB-124*5", "官方仓库存": 700},
            {"销售SKU": "JEB-124*10", "官方仓库存": 400},
            {"销售SKU": "JEB-124*20", "官方仓库存": 180},
        ]
    )


def df_to_records(df: pd.DataFrame) -> list[dict]:
    export_df = df.copy()
    for col in export_df.columns:
        if pd.api.types.is_datetime64_any_dtype(export_df[col]):
            export_df[col] = export_df[col].dt.strftime("%Y-%m-%d")
        else:
            export_df[col] = export_df[col].map(lambda value: value.isoformat() if isinstance(value, date) else value)
    return export_df.to_dict(orient="records")


def records_to_df(records: list[dict] | None, fallback: pd.DataFrame) -> pd.DataFrame:
    if not records:
        return fallback.copy()
    df = pd.DataFrame(records)
    for col in df.columns:
        if "日期" in str(col) or "时间" in str(col):
            df[col] = pd.to_datetime(df[col], errors="coerce")
    if "预计到达日期" in df.columns:
        df = df.sort_values("预计到达日期", na_position="last").reset_index(drop=True)
    return df


def load_app_state() -> dict:
    if not STATE_PATH.exists():
        return {}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_app_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state_text = json.dumps(state, ensure_ascii=False, indent=2)
    if STATE_PATH.exists() and STATE_PATH.read_text(encoding="utf-8") == state_text:
        return
    STATE_PATH.write_text(state_text, encoding="utf-8")


def clamp_int(value, default: int, min_value: int, max_value: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(min_value, min(number, max_value))


def init_widget_state(key: str, value) -> None:
    if key not in st.session_state:
        st.session_state[key] = value


def get_product_state(saved_state: dict, base_product: str) -> dict:
    product_states = saved_state.get("product_states")
    if isinstance(product_states, dict) and isinstance(product_states.get(base_product), dict):
        return product_states[base_product]

    return {
        "overseas_stock": saved_state.get("overseas_stock", 5000),
        "official_stock_table": saved_state.get("official_stock_table"),
        "inbound_df": saved_state.get("inbound_df"),
        "planned_shipment_df": saved_state.get("planned_shipment_df"),
        "shipment_calc_mode": saved_state.get("shipment_calc_mode"),
    }


def update_product_state(saved_state: dict, base_product: str, product_state: dict) -> dict:
    product_states = saved_state.get("product_states")
    if not isinstance(product_states, dict):
        product_states = {}
    else:
        product_states = product_states.copy()

    product_states[base_product] = product_state
    return product_states


def set_forecast_method(method: str) -> None:
    st.session_state["forecast_method"] = method


def read_table_flexible(uploaded_file) -> pd.DataFrame:
    file_name = getattr(uploaded_file, "name", "").lower()
    if file_name.endswith((".xlsx", ".xls")):
        return pd.read_excel(uploaded_file)

    try:
        return pd.read_csv(uploaded_file)
    except UnicodeDecodeError:
        uploaded_file.seek(0)
        return pd.read_csv(uploaded_file, encoding="gb18030")


def clean_date_series(series: pd.Series) -> pd.Series:
    raw = series.copy()
    text = raw.astype(str).str.strip()
    text = text.str.replace("\ufeff", "", regex=False)
    text = text.str.replace("年", "-", regex=False).str.replace("月", "-", regex=False).str.replace("日", "", regex=False)
    text = text.str.replace(".", "-", regex=False).str.replace("/", "-", regex=False)
    text = text.str.replace("T", " ", regex=False)
    text = text.str.replace(r"\s+", " ", regex=True)

    parsed = pd.to_datetime(text, errors="coerce", format="mixed")

    numeric = pd.to_numeric(text, errors="coerce")
    ymd_parts = text.str.extract(r"(?P<year>\d{4})-(?P<month>\d{1,2})-(?P<day>\d{1,2})")
    ymd_mask = parsed.isna() & ymd_parts.notna().all(axis=1)
    if ymd_mask.any():
        normalized_ymd = (
            ymd_parts.loc[ymd_mask, "year"]
            + "-"
            + ymd_parts.loc[ymd_mask, "month"].str.zfill(2)
            + "-"
            + ymd_parts.loc[ymd_mask, "day"].str.zfill(2)
        )
        parsed.loc[ymd_mask] = pd.to_datetime(normalized_ymd, format="%Y-%m-%d", errors="coerce")

    yyyymmdd_mask = parsed.isna() & text.str.fullmatch(r"\d{8}", na=False)
    if yyyymmdd_mask.any():
        parsed.loc[yyyymmdd_mask] = pd.to_datetime(text.loc[yyyymmdd_mask], format="%Y%m%d", errors="coerce")

    excel_mask = parsed.isna() & numeric.between(20000, 80000)
    if excel_mask.any():
        parsed.loc[excel_mask] = pd.to_datetime(numeric.loc[excel_mask], unit="D", origin="1899-12-30", errors="coerce")

    return parsed


def normalize_sales_lines(uploaded_file, edited_sales: pd.DataFrame) -> pd.DataFrame:
    df = read_table_flexible(uploaded_file) if uploaded_file is not None else edited_sales.copy()
    original_rows = len(df)
    rename_map = {}
    for col in df.columns:
        lowered = str(col).lower().strip()
        compact = lowered.replace(" ", "").replace("_", "")
        if lowered in {
            "date",
            "日期",
            "day",
            "order_date",
            "日期时间",
            "订购时间",
            "下单时间",
            "订单时间",
            "付款时间",
            "创建时间",
            "purchase date",
            "purchase_date",
            "order time",
            "order_time",
            "ordered_at",
            "created_at",
        } or any(keyword in compact for keyword in ["订购", "下单", "订单时间", "付款时间", "创建时间"]):
            rename_map[col] = "日期"
        elif lowered in {"sku", "销售sku", "销售 sku", "平台sku", "平台 sku", "seller_sku", "msku"} or "sku" in compact:
            rename_map[col] = "销售SKU"
        elif lowered in {"sales", "sale", "qty", "quantity", "销量", "销售数量", "订单量"}:
            rename_map[col] = "销量"
    df = df.rename(columns=rename_map)

    required = {"日期", "销售SKU", "销量"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"销售数据缺少列：{', '.join(sorted(missing))}。需要包含 日期、销售SKU、销量。")

    df = df[["日期", "销售SKU", "销量"]].copy()
    df["日期"] = clean_date_series(df["日期"]).dt.normalize()
    df["销售SKU"] = df["销售SKU"].astype(str).str.strip()
    df["销量"] = pd.to_numeric(df["销量"], errors="coerce")
    df = df.dropna()
    df = df[(df["销售SKU"] != "") & (df["销量"] >= 0)]

    if df.empty:
        raise ValueError("销售数据为空，请检查日期、销售SKU 和销量。")

    cleaned_rows = len(df)
    df.attrs["dropped_rows"] = original_rows - cleaned_rows
    return df.sort_values(["日期", "销售SKU"])


def normalize_mapping(uploaded_file, edited_mapping: pd.DataFrame) -> pd.DataFrame:
    df = read_table_flexible(uploaded_file) if uploaded_file is not None else edited_mapping.copy()
    rename_map = {}
    for col in df.columns:
        lowered = str(col).lower().strip()
        if lowered in {"sku", "销售sku", "销售 sku", "平台sku", "平台 sku", "seller_sku", "msku"}:
            rename_map[col] = "销售SKU"
        elif lowered in {"base_product", "base sku", "base_sku", "product", "基础产品", "产品编码", "基础产品编码"}:
            rename_map[col] = "基础产品"
        elif lowered in {"unit_multiplier", "multiplier", "pack_size", "bundle_qty", "倍率", "单位倍率", "包装数量", "单套数量"}:
            rename_map[col] = "单位倍率"
    df = df.rename(columns=rename_map)

    required = {"销售SKU", "基础产品", "单位倍率"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"映射表缺少列：{', '.join(sorted(missing))}。需要包含 销售SKU、基础产品、单位倍率。")

    df = df[["销售SKU", "基础产品", "单位倍率"]].copy()
    df["销售SKU"] = df["销售SKU"].astype(str).str.strip()
    df["基础产品"] = df["基础产品"].astype(str).str.strip()
    df["单位倍率"] = pd.to_numeric(df["单位倍率"], errors="coerce")
    df = df.dropna()
    df = df[(df["销售SKU"] != "") & (df["基础产品"] != "") & (df["单位倍率"] > 0)]

    if df.empty:
        raise ValueError("SKU 映射表为空，请检查销售SKU、基础产品和单位倍率。")

    return df.drop_duplicates(subset=["销售SKU"], keep="last")


def aggregate_base_sales(sales_lines: pd.DataFrame, mapping: pd.DataFrame, base_product: str) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    merged = sales_lines.merge(mapping, on="销售SKU", how="left")
    missing_skus = sorted(merged.loc[merged["基础产品"].isna(), "销售SKU"].unique().tolist())
    merged = merged.dropna(subset=["基础产品", "单位倍率"])
    merged["基础产品销量"] = merged["销量"] * merged["单位倍率"]

    sku_breakdown = (
        merged[merged["基础产品"] == base_product]
        .groupby("销售SKU", as_index=False)
        .agg(销量=("销量", "sum"), 基础产品销量=("基础产品销量", "sum"))
        .sort_values("基础产品销量", ascending=False)
    )

    daily = (
        merged[merged["基础产品"] == base_product]
        .groupby("日期", as_index=False)["基础产品销量"]
        .sum()
        .rename(columns={"基础产品销量": "销量"})
        .sort_values("日期")
    )

    if len(daily) < 1:
        raise ValueError(f"{base_product} 没有可用销量数据。")

    return daily, sku_breakdown, missing_skus


def sales_data_summary(sales_lines: pd.DataFrame) -> dict:
    if sales_lines.empty:
        return {
            "rows": 0,
            "sku_count": 0,
            "total_sales": 0,
            "start": None,
            "end": None,
        }

    dates = pd.to_datetime(sales_lines["日期"], errors="coerce")
    return {
        "rows": int(len(sales_lines)),
        "sku_count": int(sales_lines["销售SKU"].nunique()),
        "total_sales": float(sales_lines["销量"].sum()),
        "start": dates.min().date() if dates.notna().any() else None,
        "end": dates.max().date() if dates.notna().any() else None,
    }


def normalize_official_stock(stock_df: pd.DataFrame, mapping: pd.DataFrame, base_product: str) -> tuple[int, pd.DataFrame, list[str]]:
    df = stock_df.copy()
    rename_map = {}
    for col in df.columns:
        lowered = str(col).lower().strip()
        if lowered in {"sku", "销售sku", "销售 sku", "平台sku", "平台 sku", "seller_sku", "msku"}:
            rename_map[col] = "销售SKU"
        elif lowered in {"stock", "inventory", "qty", "quantity", "库存", "官方仓库存", "可发库存"}:
            rename_map[col] = "官方仓库存"
    df = df.rename(columns=rename_map)

    required = {"销售SKU", "官方仓库存"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"官方仓库存表缺少列：{', '.join(sorted(missing))}。需要包含 销售SKU、官方仓库存。")

    df = df[["销售SKU", "官方仓库存"]].copy()
    df["销售SKU"] = df["销售SKU"].astype(str).str.strip()
    df["官方仓库存"] = pd.to_numeric(df["官方仓库存"], errors="coerce").fillna(0)
    df = df[(df["销售SKU"] != "") & (df["官方仓库存"] > 0)]

    merged = df.merge(mapping, on="销售SKU", how="left")
    missing_skus = sorted(merged.loc[merged["基础产品"].isna(), "销售SKU"].unique().tolist())
    merged = merged.dropna(subset=["基础产品", "单位倍率"])
    merged["基础产品可发数量"] = merged["官方仓库存"] * merged["单位倍率"]
    selected = merged[merged["基础产品"] == base_product].copy()

    total_base_units = int(np.floor(selected["基础产品可发数量"].sum())) if not selected.empty else 0
    display_df = selected[["销售SKU", "官方仓库存", "单位倍率", "基础产品可发数量"]].sort_values("基础产品可发数量", ascending=False)
    return total_base_units, display_df, missing_skus


def prepare_forecast_history(sales_df: pd.DataFrame, exclude_today: bool = True) -> pd.DataFrame:
    history = sales_df.copy().sort_values("日期")
    history["日期"] = pd.to_datetime(history["日期"])
    if exclude_today and len(history) > 1 and history["日期"].max().date() >= date.today():
        history = history[history["日期"].dt.date < date.today()]
    return history if not history.empty else sales_df.copy().sort_values("日期")


def forecast_sales(
    sales_df: pd.DataFrame,
    horizon: int,
    scenario_factor: float,
    method: str = "30天日均",
    exclude_today: bool = True,
) -> pd.DataFrame:
    history = prepare_forecast_history(sales_df, exclude_today=exclude_today)
    values = history["销量"].to_numpy(dtype=float)
    last_7 = values[-7:]
    last_14 = values[-14:] if len(values) >= 14 else values
    last_30 = values[-30:] if len(values) >= 30 else values

    avg_7 = float(np.mean(last_7))
    avg_14 = float(np.mean(last_14))
    avg_30 = float(np.mean(last_30))

    if len(values) >= 14:
        previous_7 = values[-14:-7]
        weekly_trend = (np.mean(last_7) - np.mean(previous_7)) / max(np.mean(previous_7), 1)
    else:
        weekly_trend = 0.0

    if method == "7天日均":
        base = avg_7
        weekly_trend = 0.0
    elif method == "14天日均":
        base = avg_14
        weekly_trend = 0.0
    elif method == "30天日均":
        base = avg_30
        weekly_trend = 0.0
    else:
        base = avg_7 * 0.55 + avg_14 * 0.25 + avg_30 * 0.20
        weekly_trend = float(np.clip(weekly_trend, -0.15, 0.15))

    start = pd.to_datetime(sales_df["日期"]).max().date() + timedelta(days=1)
    rows = []
    for idx in range(horizon):
        trend_ramp = min(idx / max(horizon - 1, 1), 1)
        trend_multiplier = 1 + weekly_trend * trend_ramp
        demand = base * trend_multiplier * scenario_factor
        rows.append({"日期": start + timedelta(days=idx), "预测销量": max(demand, 0)})

    return pd.DataFrame(rows)


def normalize_shipment_table(shipment_df: pd.DataFrame, default_mode: str) -> pd.DataFrame:
    df = shipment_df.copy()
    if df.empty:
        return pd.DataFrame(columns=["单号", "预计到达日期", "数量", "运输方式", "已上架"])

    if "单号" not in df.columns:
        df["单号"] = ""
    if "运输方式" not in df.columns:
        df["运输方式"] = default_mode
    if "已上架" not in df.columns:
        df["已上架"] = False

    df["单号"] = df["单号"].fillna("").astype(str).str.strip()
    df["运输方式"] = df["运输方式"].fillna(default_mode).replace("", default_mode)
    df["已上架"] = df["已上架"].map(lambda value: str(value).lower() in {"true", "1", "yes", "y"} if isinstance(value, str) else bool(value))
    df["预计到达日期"] = pd.to_datetime(df["预计到达日期"], errors="coerce").dt.date
    df["数量"] = pd.to_numeric(df["数量"], errors="coerce").fillna(0)
    df = df.dropna(subset=["预计到达日期"])
    df = df[df["数量"] > 0]
    return df[["单号", "预计到达日期", "数量", "运输方式", "已上架"]].sort_values("预计到达日期").reset_index(drop=True)


def remove_stocked_shipments(shipment_df: pd.DataFrame, default_mode: str) -> pd.DataFrame:
    df = normalize_shipment_table(shipment_df, default_mode)
    return df[~df["已上架"]].reset_index(drop=True)


def normalize_inbound(inbound_df: pd.DataFrame) -> pd.DataFrame:
    return normalize_shipment_table(inbound_df, "其他")


def combine_shipment_tables(inbound_df: pd.DataFrame, planned_df: pd.DataFrame, include_planned: bool) -> pd.DataFrame:
    inbound = normalize_inbound(inbound_df)
    if not include_planned:
        return inbound

    planned = normalize_shipment_table(planned_df, "计划发货")
    if inbound.empty:
        return planned
    if planned.empty:
        return inbound
    return pd.concat([inbound, planned], ignore_index=True).sort_values("预计到达日期").reset_index(drop=True)


def simulate_inventory(
    forecast_df: pd.DataFrame,
    overseas_stock: int,
    inbound_df: pd.DataFrame,
    extra_shipments: list[ShipmentAdvice] | None = None,
) -> pd.DataFrame:
    extra_shipments = extra_shipments or []
    inbound_by_date: dict[date, float] = {}

    for _, row in inbound_df.iterrows():
        arrival = row["预计到达日期"]
        inbound_by_date[arrival] = inbound_by_date.get(arrival, 0) + float(row["数量"])

    for shipment in extra_shipments:
        inbound_by_date[shipment.arrival_date] = inbound_by_date.get(shipment.arrival_date, 0) + shipment.quantity

    stock = float(overseas_stock)
    rows = []
    for _, row in forecast_df.iterrows():
        current_date = row["日期"]
        inbound_qty = inbound_by_date.get(current_date, 0)
        stock += inbound_qty
        demand = float(row["预测销量"])
        ending_stock = stock - demand
        rows.append(
            {
                "日期": current_date,
                "预测销量": demand,
                "到货入库": inbound_qty,
                "期末库存": ending_stock,
                "可售天数": ending_stock / max(demand, 1),
            }
        )
        stock = ending_stock

    return pd.DataFrame(rows)


def first_stockout(sim_df: pd.DataFrame) -> date | None:
    stockout = sim_df[sim_df["期末库存"] < 0]
    if stockout.empty:
        return None
    return stockout.iloc[0]["日期"]


def demand_until(forecast_df: pd.DataFrame, end_date: date) -> float:
    return float(forecast_df[forecast_df["日期"] <= end_date]["预测销量"].sum())


WEEKDAY_OPTIONS = {
    "周一": 0,
    "周二": 1,
    "周三": 2,
    "周四": 3,
    "周五": 4,
    "周六": 5,
    "周日": 6,
}


def next_weekday(start_date: date, weekday: int) -> date:
    days_ahead = (weekday - start_date.weekday()) % 7
    return start_date + timedelta(days=days_ahead)


def calculate_sea_schedule(
    start_date: date,
    cutoff_weekday: int,
    sailing_weekday: int,
    ocean_lead_days: int,
) -> tuple[date, date, date]:
    cutoff_date = next_weekday(start_date, cutoff_weekday)
    sailing_date = next_weekday(cutoff_date + timedelta(days=1), sailing_weekday)
    arrival_date = sailing_date + timedelta(days=ocean_lead_days)
    return cutoff_date, sailing_date, arrival_date


def build_advice(
    forecast_df: pd.DataFrame,
    inbound_df: pd.DataFrame,
    official_stock: int,
    overseas_stock: int,
    air_lead_days: int,
    sea_arrival: date,
    safety_days: int,
    target_days: int,
) -> tuple[list[ShipmentAdvice], str]:
    today = date.today()
    current_saleable_stock = overseas_stock + official_stock
    base_sim = simulate_inventory(forecast_df, current_saleable_stock, inbound_df)
    stockout = first_stockout(base_sim)
    avg_daily = float(forecast_df["预测销量"].mean())
    existing_inbound = float(inbound_df["数量"].sum()) if not inbound_df.empty else 0

    target_qty = int(np.ceil(avg_daily * target_days))
    projected_available = current_saleable_stock + existing_inbound
    total_horizon_demand = float(forecast_df["预测销量"].sum())
    long_term_gap = max(target_qty + total_horizon_demand - projected_available, 0)
    long_term_gap = min(int(np.ceil(long_term_gap)), int(official_stock))

    if stockout is None:
        if long_term_gap <= 0:
            return [], "按当前库存和在途计划，预测周期内暂无明显缺货风险。"
        return [
            ShipmentAdvice(
                mode="海运",
                quantity=long_term_gap,
                arrival_date=sea_arrival,
                note="当前不紧急，优先用海运补足目标覆盖天数。",
            )
        ], "预测周期内暂无缺货，但建议补一票海运维持后续库存水位。"

    air_arrival = today + timedelta(days=air_lead_days)

    if sea_arrival <= stockout - timedelta(days=safety_days):
        qty = min(long_term_gap or int(np.ceil(avg_daily * target_days)), int(official_stock))
        return [
            ShipmentAdvice(
                mode="海运",
                quantity=qty,
                arrival_date=sea_arrival,
                note="海运预计能在缺货前到达，优先选择成本更低的海运。",
            )
        ], f"预计 {stockout} 缺货，海运来得及覆盖。"

    air_need_end = min(sea_arrival - timedelta(days=1), forecast_df["日期"].max())
    urgent_gap = demand_until(forecast_df, air_need_end) - current_saleable_stock
    urgent_gap -= (
        float(inbound_df[inbound_df["预计到达日期"] <= air_need_end]["数量"].sum())
        if not inbound_df.empty
        else 0
    )
    urgent_qty = max(int(np.ceil(urgent_gap + avg_daily * safety_days)), 0)
    urgent_qty = min(urgent_qty, int(official_stock))
    remaining_stock = max(int(official_stock) - urgent_qty, 0)
    sea_qty = min(max(long_term_gap - urgent_qty, int(np.ceil(avg_daily * target_days))), remaining_stock)

    advice = []
    if air_arrival <= stockout:
        if urgent_qty > 0:
            advice.append(
                ShipmentAdvice(
                    mode="空运",
                    quantity=urgent_qty,
                    arrival_date=air_arrival,
                    note="海运来不及，空运用于覆盖近期断货风险。",
                )
            )
        if sea_qty > 0:
            advice.append(
                ShipmentAdvice(
                    mode="海运",
                    quantity=sea_qty,
                    arrival_date=sea_arrival,
                    note="海运用于补长期库存，降低整体物流成本。",
                )
            )
        return advice, f"预计 {stockout} 缺货，建议空运救急并搭配海运补长期库存。"

    fallback_qty = min(max(long_term_gap, int(np.ceil(avg_daily * target_days))), int(official_stock))
    return [
        ShipmentAdvice(
            mode="空运",
            quantity=fallback_qty,
            arrival_date=air_arrival,
            note="缺货风险很近，当前设置下只有空运最可能降低风险。",
        )
    ], "缺货风险很近，请优先空运并确认实际最早到达时间。"


def inventory_chart(base_sim: pd.DataFrame, recommended_sim: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=base_sim["日期"],
            y=base_sim["期末库存"],
            mode="lines+markers",
            name="当前计划库存",
            line=dict(color="#1f77b4", width=3),
            hovertemplate="日期：%{x}<br>期末库存：%{y:.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=recommended_sim["日期"],
            y=recommended_sim["期末库存"],
            mode="lines+markers",
            name="采纳建议后库存",
            line=dict(color="#2ca02c", width=3, dash="dash"),
            hovertemplate="日期：%{x}<br>期末库存：%{y:.0f}<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_dash="dot", line_color="#c0392b")
    fig.update_layout(
        height=460,
        template="plotly_white",
        hovermode="x unified",
        xaxis_title="日期",
        yaxis_title="基础产品期末库存",
        xaxis_tickformat="%Y-%m-%d",
        legend=dict(orientation="h", y=1.08),
        margin=dict(l=40, r=24, t=45, b=40),
    )
    return fig


def build_plan_detail_table(base_sim: pd.DataFrame, recommended_sim: pd.DataFrame) -> pd.DataFrame:
    current_detail = base_sim.rename(
        columns={
            "到货入库": "当前计划到货入库",
            "期末库存": "当前计划期末库存",
            "可售天数": "当前计划可售天数",
        }
    )[["日期", "预测销量", "当前计划到货入库", "当前计划期末库存", "当前计划可售天数"]]
    recommended_detail = recommended_sim.rename(
        columns={
            "到货入库": "采纳建议到货入库",
            "期末库存": "采纳建议后期末库存",
            "可售天数": "采纳建议后可售天数",
        }
    )[["日期", "采纳建议到货入库", "采纳建议后期末库存", "采纳建议后可售天数"]]
    return current_detail.merge(recommended_detail, on="日期", how="left")


def sales_chart(sales_df: pd.DataFrame, forecast_df: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=sales_df["日期"],
            y=sales_df["销量"],
            name="历史基础产品销量",
            marker_color="#6c7a89",
            hovertemplate="日期：%{x}<br>基础产品销量：%{y:.0f}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=forecast_df["日期"],
            y=forecast_df["预测销量"],
            mode="lines+markers",
            name="预测基础产品销量",
            line=dict(color="#d35400", width=3),
            hovertemplate="日期：%{x}<br>预测销量：%{y:.0f}<extra></extra>",
        )
    )
    fig.update_layout(
        height=360,
        template="plotly_white",
        hovermode="x unified",
        xaxis_title="日期",
        yaxis_title="基础产品销量",
        legend=dict(orientation="h", y=1.08),
        margin=dict(l=40, r=24, t=45, b=40),
    )
    return fig


def main() -> None:
    saved_state = load_app_state()
    forecast_options = ["7天日均", "14天日均", "30天日均", "加权趋势"]
    scenario_options = ["保守", "基准", "积极"]
    weekday_options = list(WEEKDAY_OPTIONS.keys())

    init_widget_state("horizon", clamp_int(saved_state.get("horizon"), 60, 30, 120))
    init_widget_state("scenario", saved_state.get("scenario") if saved_state.get("scenario") in scenario_options else "基准")
    init_widget_state(
        "forecast_method",
        saved_state.get("forecast_method") if saved_state.get("forecast_method") in forecast_options else "30天日均",
    )
    init_widget_state("exclude_today", bool(saved_state.get("exclude_today", True)))
    init_widget_state("safety_days", clamp_int(saved_state.get("safety_days"), 7, 0, 30))
    init_widget_state("target_days", clamp_int(saved_state.get("target_days"), 45, 7, 180))
    init_widget_state("air_lead_days", clamp_int(saved_state.get("air_lead_days"), 7, 1, 60))
    init_widget_state(
        "sea_cutoff_day",
        saved_state.get("sea_cutoff_day") if saved_state.get("sea_cutoff_day") in weekday_options else "周六",
    )
    init_widget_state(
        "sea_sailing_day",
        saved_state.get("sea_sailing_day") if saved_state.get("sea_sailing_day") in weekday_options else "周三",
    )
    init_widget_state(
        "sea_ocean_days",
        clamp_int(saved_state.get("sea_ocean_days", saved_state.get("sea_lead_days")), 35, 1, 120),
    )

    st.markdown('<div class="main-title">库存发货规划工具</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="subtle">把平台销售 SKU 销量换算成基础产品单只消耗，再结合库存、在途和运输时效生成发货建议。</div>',
        unsafe_allow_html=True,
    )
    st.divider()

    with st.sidebar:
        st.header("规划参数")
        horizon = st.slider("预测天数", 30, 120, step=15, key="horizon")
        scenario = st.select_slider(
            "销量情景",
            options=scenario_options,
            key="scenario",
            help="保守按 -10%，积极按 +15% 估算。",
        )
        scenario_factor = {"保守": 0.9, "基准": 1.0, "积极": 1.15}[scenario]
        st.caption("预测方法")
        method_cols = st.columns(2)
        for method_idx, method in enumerate(forecast_options):
            method_cols[method_idx % 2].button(
                method,
                key=f"forecast_method_btn_{method_idx}",
                type="primary" if st.session_state["forecast_method"] == method else "secondary",
                use_container_width=True,
                on_click=set_forecast_method,
                args=(method,),
            )
        forecast_method = st.session_state["forecast_method"]
        st.caption("30天日均更稳；加权趋势会参考最近 7/14/30 天变化，并限制趋势放大。")
        exclude_today = st.checkbox("排除今天未完整销量", key="exclude_today")
        safety_days = st.number_input("安全缓冲天数", min_value=0, max_value=30, step=1, key="safety_days")
        target_days = st.number_input("目标覆盖天数", min_value=7, max_value=180, step=1, key="target_days")
        air_lead_days = st.number_input("空运时效（天）", min_value=1, max_value=60, step=1, key="air_lead_days")
        sea_cutoff_day = st.selectbox(
            "海运截单日",
            options=weekday_options,
            key="sea_cutoff_day",
        )
        sea_sailing_day = st.selectbox(
            "海运开船日",
            options=weekday_options,
            key="sea_sailing_day",
        )
        sea_ocean_days = st.number_input("开船后到仓天数", min_value=1, max_value=120, step=1, key="sea_ocean_days")
        if st.button("重新计算", type="primary", use_container_width=True):
            st.session_state["last_manual_recalc"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            st.rerun()
        if st.session_state.get("last_manual_recalc"):
            st.caption(f"最近手动计算：{st.session_state['last_manual_recalc']}")

    input_col, mapping_col = st.columns([1.1, 0.9])
    with input_col:
        st.subheader("平台销售 SKU 销量")
        sales_upload = st.file_uploader(
            "上传平台销量 CSV / Excel（可选）",
            type=["csv", "xlsx", "xls"],
            help="需要包含 日期/订购时间、销售SKU、销量。支持带时分秒、斜杠日期、中文日期、YYYYMMDD 和 Excel 日期序列号。",
        )
        sales_editor_source = records_to_df(saved_state.get("sales_lines"), build_default_sales())
        uploaded_sales_dropped_rows = 0
        if sales_upload is not None:
            try:
                sales_editor_source = normalize_sales_lines(sales_upload, pd.DataFrame())
                uploaded_sales_dropped_rows = int(sales_editor_source.attrs.get("dropped_rows", 0))
                st.success(f"已识别 {len(sales_editor_source)} 行销售数据，并填充到下方表格。")
            except Exception as exc:
                st.error(f"销售表识别失败：{exc}")
                return

        edited_sales = st.data_editor(
            sales_editor_source,
            use_container_width=True,
            num_rows="dynamic",
            height=330,
            key=f"sales_editor_{getattr(sales_upload, 'name', 'default')}",
            column_config={
                "日期": st.column_config.DateColumn("日期"),
                "销售SKU": st.column_config.TextColumn("销售SKU"),
                "销量": st.column_config.NumberColumn("销量", min_value=0, step=1),
            },
        )

    try:
        sales_lines_for_mapping = normalize_sales_lines(None, edited_sales)
        sales_lines_for_mapping.attrs["dropped_rows"] = uploaded_sales_dropped_rows
    except Exception as exc:
        st.error(str(exc))
        return

    with input_col:
        source_label = getattr(sales_upload, "name", None) or "本地缓存/页面表格"
        summary = sales_data_summary(sales_lines_for_mapping)
        st.info(
            f"当前销售数据：{source_label}｜"
            f"日期范围：{summary['start']} 至 {summary['end']}｜"
            f"明细行数：{summary['rows']:,}｜"
            f"销售SKU数：{summary['sku_count']:,}｜"
            f"销量合计：{summary['total_sales']:,.0f}"
        )

    with mapping_col:
        st.subheader("SKU 到基础产品映射")
        mapping_upload = st.file_uploader(
            "上传映射表 CSV / Excel（可选）",
            type=["csv", "xlsx", "xls"],
            help="需要包含 销售SKU、基础产品、单位倍率。比如 JEB-124*3 对应 JEB-124，倍率为 3。",
        )
        if sales_upload is not None:
            mapping_editor_source = infer_mapping_from_sales(sales_lines_for_mapping)
        else:
            mapping_editor_source = records_to_df(saved_state.get("mapping"), infer_mapping_from_sales(sales_lines_for_mapping))
        if mapping_upload is not None:
            try:
                mapping_editor_source = normalize_mapping(mapping_upload, pd.DataFrame())
                st.success(f"已识别 {len(mapping_editor_source)} 行映射数据，并填充到下方表格。")
            except Exception as exc:
                st.error(f"映射表识别失败：{exc}")
                return
        else:
            st.caption("未上传映射表时，会根据销售表里的 SKU 自动生成；如 JEB-124*3 会识别为 JEB-124，倍率 3。")

        edited_mapping = st.data_editor(
            mapping_editor_source,
            use_container_width=True,
            num_rows="dynamic",
            height=250,
            key=f"mapping_editor_{getattr(mapping_upload, 'name', 'auto')}_{len(mapping_editor_source)}",
            column_config={
                "销售SKU": st.column_config.TextColumn("销售SKU"),
                "基础产品": st.column_config.TextColumn("基础产品"),
                "单位倍率": st.column_config.NumberColumn("单位倍率", min_value=0.01, step=1),
            },
        )

    try:
        sales_lines = normalize_sales_lines(None, edited_sales)
        sales_lines.attrs["dropped_rows"] = uploaded_sales_dropped_rows
        mapping = normalize_mapping(None, edited_mapping)
    except Exception as exc:
        st.error(str(exc))
        return

    base_products = sorted(mapping["基础产品"].unique().tolist())
    selected_base_product = st.selectbox("选择要规划的基础产品", options=base_products)
    product_state = get_product_state(saved_state, selected_base_product)
    product_key = re.sub(r"[^0-9A-Za-z_\-]+", "_", selected_base_product)
    official_stock_data_key = f"official_stock_editor_data_{product_key}"

    stock_col, inbound_col = st.columns([0.8, 1.2])
    with stock_col:
        st.subheader("基础产品库存")
        overseas_stock = st.number_input(
            "海外仓当前可售库存（单只）",
            min_value=0,
            value=int(product_state.get("overseas_stock", 5000)),
            step=10,
            key=f"overseas_stock_{product_key}",
        )
        st.caption("官方仓库存按销售 SKU 录入，系统会按映射表换算成基础产品单只。")
        official_stock_source = (
            build_default_official_stock(mapping)
            if sales_upload is not None
            else records_to_df(product_state.get("official_stock_table"), build_default_official_stock(mapping))
        )
        if official_stock_data_key not in st.session_state:
            st.session_state[official_stock_data_key] = official_stock_source
        official_stock_table = st.data_editor(
            st.session_state[official_stock_data_key],
            use_container_width=True,
            num_rows="dynamic",
            height=210,
            key=f"official_stock_editor_{product_key}_{len(mapping)}",
            column_config={
                "销售SKU": st.column_config.TextColumn("销售SKU"),
                "官方仓库存": st.column_config.NumberColumn("官方仓库存", min_value=0, step=1),
            },
        )
        st.session_state[official_stock_data_key] = official_stock_table
        if st.button("应用库存数据", use_container_width=True, key=f"apply_official_stock_{product_key}"):
            st.session_state[official_stock_data_key] = official_stock_table

    with inbound_col:
        st.subheader("基础产品在途")
        default_inbound_df = records_to_df(
            product_state.get("inbound_df"),
            pd.DataFrame(
                [
                    {
                        "单号": "",
                        "预计到达日期": date.today() + timedelta(days=18),
                        "数量": 3000,
                        "运输方式": "海运",
                        "已上架": False,
                    }
                ]
            ),
        ).sort_values("预计到达日期", na_position="last").reset_index(drop=True)
        default_planned_df = records_to_df(
            product_state.get("planned_shipment_df"),
            pd.DataFrame(
                [
                    {
                        "单号": "",
                        "预计到达日期": date.today() + timedelta(days=30),
                        "数量": 0,
                        "运输方式": "计划发货",
                        "已上架": False,
                    }
                ]
            ),
        ).sort_values("预计到达日期", na_position="last").reset_index(drop=True)
        inbound_data_key = f"inbound_editor_data_{product_key}"
        planned_data_key = f"planned_shipment_editor_data_{product_key}"
        shipment_mode_key = f"shipment_calc_mode_{product_key}"
        if inbound_data_key not in st.session_state:
            st.session_state[inbound_data_key] = default_inbound_df
        if planned_data_key not in st.session_state:
            st.session_state[planned_data_key] = default_planned_df
        st.session_state[inbound_data_key] = normalize_inbound(st.session_state[inbound_data_key])
        st.session_state[planned_data_key] = normalize_shipment_table(
            st.session_state[planned_data_key],
            "计划发货",
        )
        shipment_calc_options = ["仅当前在途", "当前在途 + 计划发货"]
        init_widget_state(
            shipment_mode_key,
            product_state.get("shipment_calc_mode") if product_state.get("shipment_calc_mode") in shipment_calc_options else "仅当前在途",
        )
        with st.form("inbound_form", clear_on_submit=False):
            st.caption("当前在途")
            edited_inbound_df = st.data_editor(
                st.session_state[inbound_data_key],
                use_container_width=True,
                num_rows="dynamic",
                height=145,
                key=f"inbound_editor_{product_key}",
                column_config={
                    "单号": st.column_config.TextColumn("单号"),
                    "预计到达日期": st.column_config.DateColumn("预计到达日期"),
                    "数量": st.column_config.NumberColumn("数量（单只）", min_value=0, step=1),
                    "运输方式": st.column_config.SelectboxColumn("运输方式", options=["海运", "空运", "铁路", "其他"]),
                    "已上架": st.column_config.CheckboxColumn("已上架"),
                },
            )
            st.caption("计划发货")
            edited_planned_df = st.data_editor(
                st.session_state[planned_data_key],
                use_container_width=True,
                num_rows="dynamic",
                height=145,
                key=f"planned_shipment_editor_{product_key}",
                column_config={
                    "单号": st.column_config.TextColumn("单号"),
                    "预计到达日期": st.column_config.DateColumn("预计到达日期"),
                    "数量": st.column_config.NumberColumn("数量（单只）", min_value=0, step=1),
                    "运输方式": st.column_config.SelectboxColumn("运输方式", options=["计划发货", "海运", "空运", "铁路", "其他"]),
                    "已上架": st.column_config.CheckboxColumn("已上架"),
                },
            )
            shipment_calc_mode = st.radio(
                "库存计算口径",
                options=shipment_calc_options,
                horizontal=True,
                key=shipment_mode_key,
            )
            apply_inbound = st.form_submit_button("应用到货数据", use_container_width=True)
        if apply_inbound:
            st.session_state[inbound_data_key] = remove_stocked_shipments(edited_inbound_df, "其他")
            st.session_state[planned_data_key] = remove_stocked_shipments(edited_planned_df, "计划发货")
            st.rerun()
        inbound_df = st.session_state[inbound_data_key]
        planned_shipment_df = st.session_state[planned_data_key]
        inbound_preview = normalize_inbound(inbound_df)
        planned_preview = normalize_shipment_table(planned_shipment_df, "计划发货")
        calculation_inbound_preview = combine_shipment_tables(
            inbound_preview,
            planned_preview,
            st.session_state[shipment_mode_key] == "当前在途 + 计划发货",
        )
        st.caption(f"当前在途总数量：{inbound_preview['数量'].sum():,.0f} 只")
        st.caption(
            f"计划发货总数量：{planned_preview['数量'].sum():,.0f} 只；"
            f"本次参与计算：{calculation_inbound_preview['数量'].sum():,.0f} 只"
        )

    try:
        sales_df, sku_breakdown, missing_skus = aggregate_base_sales(sales_lines, mapping, selected_base_product)
        official_stock, official_stock_breakdown, missing_official_skus = normalize_official_stock(
            st.session_state[official_stock_data_key],
            mapping,
            selected_base_product,
        )
        inbound_df = normalize_inbound(inbound_df)
        planned_shipment_df = normalize_shipment_table(planned_shipment_df, "计划发货")
        calculation_inbound_df = combine_shipment_tables(
            inbound_df,
            planned_shipment_df,
            st.session_state[shipment_mode_key] == "当前在途 + 计划发货",
        )
        inbound_total_qty = float(inbound_df["数量"].sum()) if not inbound_df.empty else 0.0
        planned_total_qty = float(planned_shipment_df["数量"].sum()) if not planned_shipment_df.empty else 0.0
        calculation_inbound_total_qty = float(calculation_inbound_df["数量"].sum()) if not calculation_inbound_df.empty else 0.0
        forecast_df = forecast_sales(sales_df, horizon, scenario_factor, forecast_method, exclude_today)
        current_saleable_stock = int(overseas_stock) + int(official_stock)
        base_sim = simulate_inventory(forecast_df, current_saleable_stock, calculation_inbound_df)
        sea_cutoff_date, sea_sailing_date, sea_arrival_date = calculate_sea_schedule(
            date.today(),
            WEEKDAY_OPTIONS[sea_cutoff_day],
            WEEKDAY_OPTIONS[sea_sailing_day],
            int(sea_ocean_days),
        )
        advice, summary = build_advice(
            forecast_df=forecast_df,
            inbound_df=calculation_inbound_df,
            official_stock=official_stock,
            overseas_stock=overseas_stock,
            air_lead_days=air_lead_days,
            sea_arrival=sea_arrival_date,
            safety_days=safety_days,
            target_days=target_days,
        )
        recommended_sim = simulate_inventory(forecast_df, current_saleable_stock, calculation_inbound_df, advice)
    except Exception as exc:
        st.error(str(exc))
        return

    if missing_skus:
        st.warning(f"以下销售 SKU 没有映射，已从计算中排除：{', '.join(missing_skus)}")
    if missing_official_skus:
        st.warning(f"以下官方仓 SKU 没有映射，已从可发库存中排除：{', '.join(missing_official_skus)}")
    dropped_rows = int(sales_lines.attrs.get("dropped_rows", 0))
    if dropped_rows > 0:
        st.warning(f"自动清洗时剔除了 {dropped_rows} 行无效销售数据，通常是日期、SKU 或销量为空/无法识别。")
    st.caption(
        f"基础产品当前在途：{inbound_total_qty:,.0f} 只 {selected_base_product}；"
        f"计划发货：{planned_total_qty:,.0f} 只；"
        f"按“{st.session_state[shipment_mode_key]}”参与计算：{calculation_inbound_total_qty:,.0f} 只。"
    )
    if len(sales_df) < 7:
        st.warning(f"{selected_base_product} 当前只有 {len(sales_df)} 天有效历史销量，仍会计算预测，但建议至少提供 7 天以上数据。")

    st.success(
        f"已完成计算：{selected_base_product} 使用 {len(sales_df)} 天历史数据，"
        f"历史基础产品销量合计 {sales_df['销量'].sum():,.0f} 只。"
    )
    save_app_state(
        {
            "horizon": horizon,
            "scenario": scenario,
            "forecast_method": forecast_method,
            "exclude_today": exclude_today,
            "safety_days": safety_days,
            "target_days": target_days,
            "air_lead_days": air_lead_days,
            "sea_cutoff_day": sea_cutoff_day,
            "sea_sailing_day": sea_sailing_day,
            "sea_ocean_days": sea_ocean_days,
            "sales_lines": df_to_records(edited_sales),
            "mapping": df_to_records(edited_mapping),
            "product_states": update_product_state(
                saved_state,
                selected_base_product,
                {
                    "overseas_stock": overseas_stock,
                    "official_stock_table": df_to_records(st.session_state[official_stock_data_key]),
                    "inbound_df": df_to_records(inbound_df),
                    "planned_shipment_df": df_to_records(planned_shipment_df),
                    "shipment_calc_mode": st.session_state[shipment_mode_key],
                },
            ),
        }
    )

    base_stockout = first_stockout(base_sim)
    recommended_stockout = first_stockout(recommended_sim)
    avg_daily = forecast_df["预测销量"].mean()
    current_cover = current_saleable_stock / max(avg_daily, 1)

    st.divider()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("基础产品", selected_base_product)
    m2.metric("预测日均消耗", f"{avg_daily:.1f} 只")
    m3.metric("当前总可售天数", f"{current_cover:.1f} 天")
    m4.metric("预计缺货日", str(base_stockout) if base_stockout else "暂无")
    st.caption(
        f"当前总可售库存：{current_saleable_stock:,} 只 {selected_base_product}"
        f"（海外仓 {int(overseas_stock):,} + 官方仓 {official_stock:,}）。"
    )

    st.subheader("发货建议")
    st.caption(
        f"当前时效：空运 {air_lead_days} 天（预计 {date.today() + timedelta(days=int(air_lead_days))} 到达），"
        f"海运 {sea_cutoff_day} 截单、{sea_sailing_day} 开船，"
        f"本轮截单 {sea_cutoff_date}，开船 {sea_sailing_date}，预计 {sea_arrival_date} 到达。"
    )
    st.info(summary)
    if advice:
        advice_df = pd.DataFrame(
            [
                {
                    "运输方式": item.mode,
                    "建议发货数量（单只）": item.quantity,
                    "预计到达日期": item.arrival_date,
                    "说明": item.note,
                }
                for item in advice
            ]
        )
        st.dataframe(advice_df, use_container_width=True, hide_index=True)
    else:
        st.success("当前不需要新增发货。")

    if recommended_stockout:
        st.warning(f"采纳建议后仍可能在 {recommended_stockout} 缺货，请提高发货量或缩短运输时效。")
    else:
        st.success("采纳建议后，当前预测周期内未发现缺货。")

    chart_col, sales_col = st.columns([1.15, 0.85])
    with chart_col:
        st.subheader("库存消耗模拟")
        st.plotly_chart(inventory_chart(base_sim, recommended_sim), use_container_width=True)
    with sales_col:
        st.subheader("基础产品销量预测")
        st.plotly_chart(sales_chart(sales_df, forecast_df), use_container_width=True)

    detail_col, breakdown_col = st.columns([1.15, 0.85])
    with detail_col:
        st.subheader("每日规划明细")
        detail_df = build_plan_detail_table(base_sim, recommended_sim)
        detail_df["日期"] = pd.to_datetime(detail_df["日期"]).dt.strftime("%Y-%m-%d")
        for col in [
            "预测销量",
            "当前计划到货入库",
            "当前计划期末库存",
            "当前计划可售天数",
            "采纳建议到货入库",
            "采纳建议后期末库存",
            "采纳建议后可售天数",
        ]:
            detail_df[col] = detail_df[col].round(1)
        st.dataframe(detail_df, use_container_width=True, height=360, hide_index=True)

    with breakdown_col:
        st.subheader("销售 SKU 消耗贡献")
        display_breakdown = sku_breakdown.copy()
        for col in ["销量", "基础产品销量"]:
            display_breakdown[col] = display_breakdown[col].round(1)
        st.dataframe(display_breakdown, use_container_width=True, height=360, hide_index=True)

        st.subheader("官方仓库存换算")
        display_official = official_stock_breakdown.copy()
        for col in ["官方仓库存", "单位倍率", "基础产品可发数量"]:
            display_official[col] = display_official[col].round(1)
        st.dataframe(display_official, use_container_width=True, height=260, hide_index=True)

    export_df = detail_df.copy()
    csv = export_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "下载规划明细 CSV",
        data=csv,
        file_name=f"{selected_base_product}_inventory_plan.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    main()
