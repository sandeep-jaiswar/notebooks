import traceback
from typing import Optional, Dict, Any, Union
from requests import Response
from utils import scrapper, urls, utils
import pandas as pd
from datetime import datetime, timedelta


class NseWrapper:
    """
    Wrapper for NSE data scraping and processing.
    """

    def get_stock_quote(self, symbol: str, raw: bool = False) -> Optional[Dict[str, Any]]:
        """
        Fetch latest stock price for a given symbol.

        Args:
            symbol: Stock symbol.
            raw: If True, return raw data from API.

        Returns:
            Processed or raw stock quote data, or None on error.
        """
        try:
            safe_symbol = symbol.replace("&", "%26")
            url = urls.nse_equity_quote.format(safe_symbol)
            resp: Optional[Response] = scrapper.get_request(url=url)

            if resp is None:
                return None

            data: Dict[str, Any] = resp.json()
            return data if raw else utils.process_stock_quote_data(quote_data=data)

        except Exception as e:
            print(f"ERROR! - {e}\n")
            traceback.print_exc()
            return None

    def get_stock_history(self, symbol: str, start_datetime: datetime, end_datetime: datetime = datetime.now(), interval: Union[int, str] = 1) -> Optional[Dict[str, Any]]:
        """
        Fetch historical stock data for a given symbol and period.

        Args:
            symbol: Stock symbol.
            period: Time period for historical data (e.g., '1m', '3m', '6m', '1y').

        Returns:
            Processed historical stock data, or None on error.
        """
        try:
            params = {
            "exch":"N",
            "tradingSymbol":f"{symbol}-EQ",
            "fromDate":int(start_datetime.timestamp()),
            "toDate":int(end_datetime.timestamp()) + timedelta(hours=5, minutes=30).seconds,
            "chartStart":0
            }
            if interval in ('D', 'W', 'M'):
                params.update({'timeInterval': 1, 'chartPeriod': str(interval), 'fromDate': int(start_datetime.timestamp()) - timedelta(hours=5, minutes=30).seconds})
            else:
                params.update({'timeInterval': int(interval), 'chartPeriod': 'I'})
            resp: Optional[Response] = scrapper.get_request(url=urls.nse_chart, headers=urls.default_headers, params=params)
            raw_data: Dict[str, Any] = resp.json()

            if resp is None:
                return None
            
            del raw_data['s']
            
            df =  pd.DataFrame(raw_data)

            return utils.process_historical_chart_response(df=df, interval=str(interval), start_datetime=start_datetime, end_datetime=end_datetime)

        except Exception as e:
            print(f"ERROR! - {e}\n")
            traceback.print_exc()
            return None