import traceback
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, TypedDict, Union, cast
import pandas as pd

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

def convert_ticks_to_ohlc(data: pd.DataFrame, interval: int, require_validation: bool = False):
    try:
        if not isinstance(data,pd.DataFrame):
            try:
                df = pd.DataFrame(data)
            except Exception:
                raise ValueError("Invalid Input Data")
        if not isinstance(interval, int):
            try:
                interval = int(interval)
            except ValueError:
                print("Interval(minutes) must be interger or String value.")

        df = data.copy()
        if require_validation:
            if not pd.api.types.is_datetime64_dtype(df['datetime']):
                df['datetime'] = pd.to_datetime(df['datetime'], unit='ms')
            df = df[(df['datetime'].dt.time >= pd.to_datetime('09:15:00').time()) & \
                    (df['datetime'].dt.time < pd.to_datetime('15:30:00').time())]

        df = df.set_index('datetime')
        df['price'] = df['price'].astype('float')
        df = df['price'].resample(rule=pd.Timedelta(minutes=interval), origin='start').agg(['first', 'max', 'min', 'last']).rename(columns={'first':'open', 'max': 'high', 'min': 'low', 'last':'close'})
        df.reset_index(inplace=True)
        return df
    except Exception as e:
        print(f'ERROR! - {e}\n')
        traceback.print_exc()
        return data

    
def process_aud(df:pd.DataFrame) -> pd.DataFrame:
    try:
        df = df[['symbol', 'series', 'lastPrice', 'previousClose', 'change', 'pchange', 'totalTradedVolume', 'totalTradedValue', 'totalMarketCap']].copy()
        df.rename(axis=1, inplace=True, mapper={'lastPrice':'close', 'previousClose': 'previous_close', 'pchange':'changepct', 'totalTradedVolume': 'volume', 'totalTradedValue': 'traded_value_cr','totalMarketCap': 'market_cap_cr'})
        df['change'] = np.round(df['change'], 2)
        df['changepct'] = np.round(df['changepct'], 2)
        df['market_cap_cr'] = np.round(df['market_cap_cr'], 2)
        df['traded_value_cr'] = np.round(df['traded_value_cr'], 2)
        df['volume'] = np.int64(df['volume'] * 1_00000)
        return df
    except:
        return df
    

def process_movers_data(data):
    try:
        df = pd.DataFrame(data['data'])
        df['change'] = round(df['ltp'] - df['prev_price'], 2)
        df = df[['symbol', 'series', 'open_price', 'high_price', 'low_price', 'ltp', 
                'prev_price', 'change', 'perChange', 'trade_quantity', 'turnover']]
        df.rename(columns={'open_price': 'open', 'high_price': 'high', 'low_price': 'low', 'ltp': 'close',
                        'prev_price': 'previous_close', 'perChange': 'changepct', 'trade_quantity': 'volume'}, inplace=True)
        df['turnover'] = round(df['turnover'] * 1_00_000, 2)
        return df
    except:
        return data


def remove_pre_and_post_market_prices_from_df(df: pd.DataFrame, unit: str = 's', interval: int = 3) -> pd.DataFrame:
    try:
        if not isinstance(df, pd.DataFrame):
            return df
        if not pd.api.types.is_datetime64_dtype(df['datetime']):
            df['temp_datetime'] = pd.to_datetime(df['datetime'], unit=unit)
        else:
            df['temp_datetime'] = df['datetime']

        df['time'] = df['temp_datetime'].dt.time
        start_time_obj = pd.to_datetime("09:15:00").time() 
        end_time_obj = pd.to_datetime("15:30:03").time()
        filtered_df = df[(df['time'] >= start_time_obj) & (df['time'] < end_time_obj)]
        return filtered_df.drop(columns=['time', 'temp_datetime'], axis=1)
    except Exception as e:
        print(f"Error occurred while removing pre and post market prices: {e}")
        return df 


def process_historical_chart_response(df: pd.DataFrame, interval: str, start_datetime: datetime, end_datetime: datetime) -> pd.DataFrame:
    try:
        expected_columns = ['datetime', 'open', 'high', 'low', 'close', 'volume']
        if len(df.columns) > len(expected_columns):
            df = df.iloc[:, :len(expected_columns)]
        elif len(df.columns) < len(expected_columns):
            raise ValueError(f"DataFrame has fewer columns ({len(df.columns)}) than expected ({len(expected_columns)}).")

        df.columns = expected_columns

        if interval in ('D', 'W', 'M'):
            df['datetime'] = pd.to_datetime(df['datetime'], unit='s')
            return df

        df = remove_pre_and_post_market_prices_from_df(df=df.copy())

        time_offset = timedelta(minutes=int(interval) - 1, seconds=59)
        df['datetime'] = pd.to_datetime(df['datetime'], unit='s') - time_offset

        def adjust_datetime(dt: pd.Timestamp) -> pd.Timestamp:
            if dt.second > 1:
                return dt.replace(second=0, microsecond=0) + timedelta(minutes=1)
            return dt.replace(second=0, microsecond=0)

        df['datetime'] = df['datetime'].map(lambda x: adjust_datetime(pd.Timestamp(x)))
        df = df[(df['datetime'] >= start_datetime) & (df['datetime'] <= end_datetime)]
        return df.reset_index(drop=True)
    except Exception as e:
        print('Exception occurred in process_historical_chart_response:', e)
        traceback.print_exc()
        return df

def process_stock_quote_data(quote_data: Dict[str, Any]) -> Dict[str, Any]:
    """Process raw NSE quote data into a structured dictionary."""
    try:
        processed_data: Dict[str, Any] = {}

        # --- Info ---
        info_raw = quote_data.get("info")
        if isinstance(info_raw, dict):
            info = cast(QuoteInfo, info_raw)
            processed_data["symbol"] = info.get("symbol")
            processed_data["name"] = info.get("companyName")
            processed_data["industry"] = info.get("industry")
            processed_data["derivatives"] = info.get("isFNOSec")

        # --- Metadata ---
        metadata_raw = quote_data.get("metadata")
        if isinstance(metadata_raw, dict):
            metadata = cast(QuoteMetadata, metadata_raw)
            processed_data["series"] = metadata.get("series")

            listing_date_str = metadata.get("listingDate")
            if listing_date_str:
                try:
                    processed_data["date_of_listing"] = datetime.strptime(
                        listing_date_str, "%d-%b-%Y"
                    ).date()
                except ValueError:
                    pass

            last_update_str = metadata.get("lastUpdateTime")
            if last_update_str:
                try:
                    processed_data["last_updated"] = datetime.strptime(
                        last_update_str, "%d-%b-%Y %H:%M:%S"
                    )
                except ValueError:
                    pass

            indices = metadata.get("pdSectorIndAll")
            if isinstance(indices, list):
                processed_data["top_indices"] = indices[:5]

        # --- Security Info ---
        security_raw = quote_data.get("securityInfo")
        if isinstance(security_raw, dict):
            security_info = cast(QuoteSecurityInfo, security_raw)
            processed_data["trading_status"] = security_info.get("tradingStatus")
            processed_data["number_of_shares"] = security_info.get("issuedSize")
            fv = security_info.get("faceValue")
            processed_data["face_value"] = float(fv) if fv else 0.0

        # --- Price Info ---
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
            processed_data["close"] = close or last_price
            processed_data["last_price"] = last_price
            processed_data["previous_close"] = price_info.get("previousClose")

            processed_data["change"] = round(float(price_info.get("change") or 0.0), 2)
            processed_data["change_percentage"] = round(float(price_info.get("pChange") or 0.0), 2)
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
