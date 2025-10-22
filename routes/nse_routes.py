from __future__ import annotations

import logging
from flask import Blueprint, jsonify, Response
from typing import Any, Dict, Tuple, Union
from services.nse_service import NseWrapper
from datetime import datetime, timedelta
import pandas as pd


nse_bp: Blueprint = Blueprint("nse", __name__)
nse_client: NseWrapper = NseWrapper()

logger = logging.getLogger(__name__)

# Allow returning either Response or (Response, status_code)
ResponseReturn = Union[Response, Tuple[Response, int]]

@nse_bp.route("/quote/<symbol>", methods=["GET"])
def get_quote(symbol: str) -> ResponseReturn:
    """
    API endpoint to fetch stock quote for a given symbol.
    """
    try:
        logger.info("Fetching quote for symbol: %s", symbol)

        data: Dict[str, Any] | None = nse_client.get_stock_quote(symbol)
        if data is None:
            error_payload: Dict[str, str] = {"error": f"No data found for {symbol}"}
            return jsonify(error_payload), 404

        return jsonify(data)

    except Exception as e:
        logger.exception("Error fetching quote for symbol %s: %s", symbol, e)
        error_payload: Dict[str, str] = {"error": str(e)}
        return jsonify(error_payload), 500
    
@nse_bp.route("/historical/<symbol>", methods=["GET"])
def get_historical_data(symbol: str) -> ResponseReturn:
    """
    API endpoint to fetch historical stock data for a given symbol.
    """
    try:
        logger.info("Fetching historical data for symbol: %s", symbol)
        data: Dict[str, Any] | None = nse_client.get_stock_history(
            symbol,
            start_datetime=datetime.now() - timedelta(days=5 * 365),
            end_datetime=datetime.now(),
            interval='D'
        )
        if data is None:
            error_payload: Dict[str, str] = {"error": f"No historical data found for {symbol}"}
            return jsonify(error_payload), 404

        if isinstance(data, pd.DataFrame):
            data = data.to_dict(orient='records')  # type: ignore[assignment]

        return jsonify(data)

    except Exception as e:
        logger.exception("Error fetching historical data for symbol %s: %s", symbol, e)
        error_payload: Dict[str, str] = {"error": str(e)}
        return jsonify(error_payload), 500
