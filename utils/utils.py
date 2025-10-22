from __future__ import annotations

import traceback
from datetime import datetime, timedelta
from typing import (
    Any,
    Dict,
    List,
    Literal,
    Optional,
    TypedDict,
    Union,
    cast,
)
from pandas import DataFrame, Series
import pandas as pd


# ==============================
# TypedDicts for structured data
# ==============================

class QuoteInfo(TypedDict, total=False):
    symbol: str
    companyName: str
    industry: str
    isFNOSec: bool


class QuoteMetadata(TypedDict, total=False):
    series: str
    listingDate: str
    lastUpdateTime: str
    pdSectorIndAll: List[str]


class QuoteSecurityInfo(TypedDict, total=False):
    tradingStatus: str
    issuedSize: Union[int, float, str]
    faceValue: Union[int, float, str]


class QuotePriceInfo(TypedDict, total=False):
    open: Optional[float]
    close: Optional[float]
    lastPrice: Optional[float]
    previousClose: Optional[float]
    change: Optional[float]
    pChange: Optional[float]
    vwap: Optional[float]
    upperCP: Optional[float]
    lowerCP: Optional[float]
    intraDayHighLow: Dict[str, float]


# ==================================
# Utility helpers (type-safe)
# ==================================


def safe_to_numeric(series: Optional[Series[Any]], errors: Literal["coerce", "raise"] = "coerce") -> Series[float]:
    """
    Convert a Series to numeric safely and consistently.
    Returns an empty float64 Series if input is None or conversion fails.
    """
    if series is None:
        return pd.Series(dtype="float64")
    try:
        converted: Series = pd.to_numeric(series, errors=errors)
        return cast(Series[float], converted)
    except Exception as exc:
        print(f"safe_to_numeric: conversion failed: {exc}")
        traceback.print_exc()
        return pd.Series(dtype="float64")


# ==================================
# DataFrame transformation utilities
# ==================================


def normalize_ohlc(df: Optional[DataFrame]) -> DataFrame:
    """
    Normalize OHLC DataFrame columns to 'Open','High','Low','Close' and coerce numerics.
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["Open", "High", "Low", "Close"])

    out = df.copy()
    rename_map: Dict[str, str] = {
        col: col.capitalize()
        for col in out.columns
        if col.lower() in {"open", "high", "low", "close"}
    }
    out.rename(columns=rename_map, inplace=True)

    for col in ("Open", "High", "Low", "Close"):
        if col in out.columns:
            out[col] = safe_to_numeric(out[col])

    out = out.dropna(subset=["Open", "High", "Low", "Close"], how="any")
    return cast(DataFrame, out.reset_index(drop=True))


def aggregate_ohlc(df: DataFrame, freq: str = "1D") -> DataFrame:
    """
    Aggregate intraday OHLC data to the specified frequency.
    Expects a 'Datetime' column.
    """
    if df is None or df.empty:
        return pd.DataFrame(columns=["Datetime", "Open", "High", "Low", "Close"])

    tmp = df.copy()
    tmp["Datetime"] = pd.to_datetime(tmp["Datetime"], errors="coerce")
    tmp.dropna(subset=["Datetime"], inplace=True)
    tmp.set_index("Datetime", inplace=True)

    agg_funcs: Dict[str, str] = {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    resampled: DataFrame = tmp.resample(freq).agg(agg_funcs).dropna()
    return resampled.reset_index()


def merge_and_validate(
    df1: Optional[DataFrame],
    df2: Optional[DataFrame],
    how: Literal["left", "right", "inner", "outer", "cross"] = "inner",
    on: Optional[str] = None,
) -> DataFrame:
    """
    Merge two DataFrames safely; returns empty DataFrame if inputs invalid.
    """
    if df1 is None or df2 is None or df1.empty or df2.empty:
        return pd.DataFrame()

    merged = pd.merge(df1, df2, how=how, on=on)
    return cast(DataFrame, merged)


def get_numeric_summary(df: DataFrame) -> DataFrame:
    """
    Return numeric summary statistics and missing counts for numeric columns.
    """
    if df is None or df.empty:
        return pd.DataFrame()

    numeric_df = df.select_dtypes(include=["number"])
    summary = numeric_df.describe().T
    summary["missing_values"] = df.shape[0] - numeric_df.count()
    return cast(DataFrame, summary.reset_index())


def preprocess_data(df: Optional[DataFrame]) -> DataFrame:
    """
    Clean and normalize a generic DataFrame:
    - Standardizes column names
    - Converts to numeric where applicable
    - Drops fully empty rows
    """
    if df is None or df.empty:
        return pd.DataFrame()

    out = df.copy()
    out.columns = [str(c).strip().title() for c in out.columns]

    for col in out.columns:
        if out[col].dtype == object:
            out[col] = safe_to_numeric(out[col])

    out.dropna(how="all", inplace=True)
    out.reset_index(drop=True, inplace=True)
    return cast(DataFrame, out)


# ==================================
# NSE-specific processing helpers
# ==================================


def convert_ticks_to_ohlc(
    data: Union[DataFrame, List[Dict[str, Any]]],
    interval: int,
    require_validation: bool = False,
) -> DataFrame:
    """Convert tick-level data to OHLC bars (minute interval)."""
    try:
        # Normalize input to DataFrame
        if isinstance(data, DataFrame):
            df: DataFrame = data.copy()
        else:
            try:
                df = pd.DataFrame(data)
            except Exception as exc:
                raise ValueError("Invalid input data for convert_ticks_to_ohlc") from exc

        # Validate required columns
        if "datetime" not in df.columns or "price" not in df.columns:
            raise KeyError("DataFrame must contain 'datetime' and 'price' columns")

        if require_validation:
            if not pd.api.types.is_datetime64_any_dtype(df["datetime"]):
                df["datetime"] = pd.to_datetime(df["datetime"], unit="ms", errors="coerce")
            market_mask = (
                (df["datetime"].dt.time >= pd.to_datetime("09:15:00").time())
                & (df["datetime"].dt.time < pd.to_datetime("15:30:00").time())
            )
            df = df.loc[market_mask]

        # Prepare for resampling
        df = df.set_index("datetime")
        # ensure price column is numeric; use df["price"] (guaranteed) to avoid Optional typing
        df["price"] = pd.to_numeric(df["price"], errors="coerce").astype(float)

        # explicit typing for Pylance
        ohlc: DataFrame = (
            df["price"]
            .resample(rule=pd.Timedelta(minutes=interval), origin="start")
            .agg(["first", "max", "min", "last"])
            .rename(columns={"first": "open", "max": "high", "min": "low", "last": "close"})
        )

        ohlc.reset_index(inplace=True)
        return cast(DataFrame, ohlc)

    except Exception as exc:  # broad for visibility here
        print(f"ERROR in convert_ticks_to_ohlc: {exc}")
        traceback.print_exc()
        return pd.DataFrame(columns=["datetime", "open", "high", "low", "close"])


def process_aud(df: DataFrame) -> DataFrame:
    """Clean and normalize audit-like dataframe fields into a standard schema."""
    try:
        expected_cols = [
            "symbol",
            "series",
            "lastPrice",
            "previousClose",
            "change",
            "pchange",
            "totalTradedVolume",
            "totalTradedValue",
            "totalMarketCap",
        ]
        missing = [c for c in expected_cols if c not in df.columns]
        if missing:
            raise KeyError(f"process_aud: missing columns {missing}")

        out = df[expected_cols].copy()

        out = out.rename(
            columns={
                "lastPrice": "close",
                "previousClose": "previous_close",
                "pchange": "changepct",
                "totalTradedVolume": "volume",
                "totalTradedValue": "traded_value_cr",
                "totalMarketCap": "market_cap_cr",
            }
        )

        # Coerce and round numeric columns safely
        for col in ("change", "changepct", "market_cap_cr", "traded_value_cr"):
            out[col] = pd.to_numeric(out[col], errors="coerce").round(2)

        # Scale and cast volume to nullable integer (Int64)
        out["volume"] = (pd.to_numeric(out["volume"], errors="coerce") * 100000).round(0).astype("Int64")

        return out.reset_index(drop=True)

    except Exception as exc:
        print(f"ERROR in process_aud: {exc}")
        traceback.print_exc()
        # Return empty DataFrame with expected columns to keep consistent typing
        return pd.DataFrame(
            columns=[
                "symbol",
                "series",
                "close",
                "previous_close",
                "change",
                "changepct",
                "volume",
                "traded_value_cr",
                "market_cap_cr",
            ]
        )


def process_movers_data(data: Dict[str, Any]) -> DataFrame:
    """Process NSE movers (gainers/losers) data into structured DataFrame."""
    try:
        raw = data.get("data", [])
        df = pd.DataFrame(raw)

        if df.empty:
            return df

        # Use direct column access (not .get) so types are Series, not Optional
        if "ltp" in df.columns:
            df["ltp"] = pd.to_numeric(df["ltp"], errors="coerce")
        else:
            df["ltp"] = pd.Series(dtype="float64")

        if "prev_price" in df.columns:
            df["prev_price"] = pd.to_numeric(df["prev_price"], errors="coerce")
        else:
            df["prev_price"] = pd.Series(dtype="float64")

        df["change"] = (df["ltp"] - df["prev_price"]).round(2)

        required_cols = [
            "symbol",
            "series",
            "open_price",
            "high_price",
            "low_price",
            "ltp",
            "prev_price",
            "change",
            "perChange",
            "trade_quantity",
            "turnover",
        ]
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise KeyError(f"process_movers_data: missing columns {missing}")

        out = df[required_cols].copy().rename(
            columns={
                "open_price": "open",
                "high_price": "high",
                "low_price": "low",
                "ltp": "close",
                "prev_price": "previous_close",
                "perChange": "changepct",
                "trade_quantity": "volume",
            }
        )

        out["turnover"] = (pd.to_numeric(out["turnover"], errors="coerce") * 100000).round(2)

        return out.reset_index(drop=True)

    except Exception as exc:
        print(f"ERROR in process_movers_data: {exc}")
        traceback.print_exc()
        return pd.DataFrame()


def remove_pre_and_post_market_prices_from_df(df: DataFrame, unit: str = "s") -> DataFrame:
    """Remove rows outside NSE market hours (09:15:00 - 15:30:03)."""
    try:
        if "datetime" not in df.columns:
            return pd.DataFrame()

        out = df.copy()
        if not pd.api.types.is_datetime64_any_dtype(out["datetime"]):
            out["datetime"] = pd.to_datetime(out["datetime"], unit=unit, errors="coerce")

        start_time = pd.to_datetime("09:15:00").time()
        end_time = pd.to_datetime("15:30:03").time()

        mask = (out["datetime"].dt.time >= start_time) & (out["datetime"].dt.time < end_time)
        return out.loc[mask].reset_index(drop=True)

    except Exception as exc:
        print(f"ERROR in remove_pre_and_post_market_prices_from_df: {exc}")
        traceback.print_exc()
        return pd.DataFrame()


def process_historical_chart_response(
    df: DataFrame, interval: str, start_datetime: datetime, end_datetime: datetime
) -> DataFrame:
    """
    Normalize historical chart rows into consistent OHLCV DataFrame and filter by datetime range.

    `interval` may be 'D','W','M' for daily/week/month or a minute string convertible to int.
    """
    try:
        if df.empty:
            return pd.DataFrame()

        expected_columns = ["datetime", "open", "high", "low", "close", "volume"]

        # Trim or validate columns
        if len(df.columns) > len(expected_columns):
            df = df.iloc[:, : len(expected_columns)].copy()
        elif len(df.columns) < len(expected_columns):
            raise ValueError("DataFrame has fewer columns than expected")

        df.columns = expected_columns

        # Daily/Weekly/Monthly: just convert and return
        if interval in ("D", "W", "M"):
            df["datetime"] = pd.to_datetime(df["datetime"], unit="s", errors="coerce")
            return df.reset_index(drop=True)

        # Convert to datetime and remove pre/post market rows
        out = remove_pre_and_post_market_prices_from_df(df.copy())
        out["datetime"] = pd.to_datetime(out["datetime"], unit="s", errors="coerce")

        # interval should be minutes (string or int). Convert to int
        try:
            minutes = int(interval)
        except Exception as exc:
            raise ValueError("Interval must be 'D','W','M' or an integer minute count") from exc

        # Subtract the time offset used in original logic
        time_offset = timedelta(minutes=minutes - 1, seconds=59)
        out["datetime"] = out["datetime"] - time_offset

        # floor to minute, then increment those rows where original seconds > 1
        original_dt = pd.to_datetime(df.iloc[out.index]["datetime"], unit="s", errors="coerce")
        floored = out["datetime"].dt.floor("T")
        secs_mask = original_dt.dt.second > 1
        floored.loc[secs_mask] = floored.loc[secs_mask] + pd.Timedelta(minutes=1)
        out["datetime"] = floored

        out = out.loc[(out["datetime"] >= start_datetime) & (out["datetime"] <= end_datetime)].reset_index(drop=True)

        return out

    except Exception as exc:
        print("Exception in process_historical_chart_response:", exc)
        traceback.print_exc()
        return pd.DataFrame()


# ===============================
# Core Quote Processor (cleaned)
# ===============================


def process_stock_quote_data(quote_data: Dict[str, Any]) -> Dict[str, Any]:
    """Process raw NSE quote data into structured output."""
    try:
        processed_data: Dict[str, Any] = {}

        info_raw = quote_data.get("info")
        if isinstance(info_raw, dict):
            info = cast(QuoteInfo, info_raw)
            processed_data["symbol"] = info.get("symbol")
            processed_data["name"] = info.get("companyName")
            processed_data["industry"] = info.get("industry")
            processed_data["derivatives"] = info.get("isFNOSec")

        metadata_raw = quote_data.get("metadata")
        if isinstance(metadata_raw, dict):
            metadata = cast(QuoteMetadata, metadata_raw)
            processed_data["series"] = metadata.get("series")

            listing_date_str = metadata.get("listingDate")
            if listing_date_str:
                try:
                    processed_data["date_of_listing"] = datetime.strptime(listing_date_str, "%d-%b-%Y").date()
                except ValueError:
                    pass

            last_update_str = metadata.get("lastUpdateTime")
            if last_update_str:
                try:
                    processed_data["last_updated"] = datetime.strptime(last_update_str, "%d-%b-%Y %H:%M:%S")
                except ValueError:
                    pass

            indices = metadata.get("pdSectorIndAll")
            if isinstance(indices, list):
                processed_data["top_indices"] = indices[:5]

        security_raw = quote_data.get("securityInfo")
        if isinstance(security_raw, dict):
            security_info = cast(QuoteSecurityInfo, security_raw)
            processed_data["trading_status"] = security_info.get("tradingStatus")
            processed_data["number_of_shares"] = security_info.get("issuedSize")

            fv = security_info.get("faceValue")
            processed_data["face_value"] = float(fv) if fv is not None and fv != "" else 0.0

        price_raw = quote_data.get("priceInfo")
        if isinstance(price_raw, dict):
            price_info = cast(QuotePriceInfo, price_raw)
            processed_data["open"] = price_info.get("open")

            intraday = price_info.get("intraDayHighLow")
            if isinstance(intraday, dict):
                processed_data["high"] = intraday.get("max")
                processed_data["low"] = intraday.get("min")

            close = price_info.get("close")
            last_price = price_info.get("lastPrice")
            processed_data["close"] = close if close is not None else last_price
            processed_data["last_price"] = last_price
            processed_data["previous_close"] = price_info.get("previousClose")

            # convert safely
            change_val = price_info.get("change")
            if change_val is None:
                processed_data["change"] = 0.0
            else:
                processed_data["change"] = round(float(change_val), 2)

            pchange_val = price_info.get("pChange")
            processed_data["change_percentage"] = round(float(pchange_val) if pchange_val is not None else 0.0, 2)
            processed_data["vwap"] = price_info.get("vwap")

            upper_cp = price_info.get("upperCP")
            lower_cp = price_info.get("lowerCP")
            if upper_cp is not None and lower_cp is not None:
                processed_data["upper_circuit"] = float(upper_cp)
                processed_data["lower_circuit"] = float(lower_cp)

            preopen_raw = quote_data.get("preOpenMarket")
            if isinstance(preopen_raw, dict):
                preopen = cast(Dict[str, Any], preopen_raw)
                processed_data["preopen_price"] = preopen.get("IEP")

        return processed_data

    except Exception:
        traceback.print_exc()
        return quote_data
