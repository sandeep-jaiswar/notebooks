from __future__ import annotations

import time
from typing import Optional, Dict, Any
import requests
from requests import Response
from traceback import print_exc
from utils import urls


def get_request(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
) -> Optional[Response]:
    """
    Perform a GET request with retries, custom headers, and session cookies for NSE.

    Args:
        url: The target URL.
        headers: Optional request headers.
        params: Optional query parameters.

    Returns:
        Response object if successful, else None.
    """
    try:
        if headers is None:
            headers = urls.get_nse_headers()

        session = requests.Session()
        # Preload NSE session token using 'first_boy' page
        page_header = urls.get_nse_headers(profile="page")
        session.get(url=urls.first_boy, headers=page_header, timeout=15)
        session_token = session.cookies.get_dict()

        for retry_count in range(3):
            sleep_time = 2**retry_count + time.time() % 1
            try:
                response: Response = session.get(
                    url=url,
                    headers=headers,
                    params=params,
                    timeout=15,
                    cookies=session_token,
                )
                response.raise_for_status()
                if response.status_code == 200:
                    return response
                time.sleep(sleep_time)

            except requests.exceptions.Timeout as e:
                print(f"Request timed out: {e}\nRetrying...")
                time.sleep(sleep_time)
                continue

            except requests.exceptions.ConnectionError as e:
                print(f"Connection error: {e}\nRetrying...")
                time.sleep(sleep_time)
                continue

            except requests.exceptions.HTTPError as e:
                print(f"HTTP error: {e}\nRetrying...")
                time.sleep(sleep_time)
                continue

            except requests.exceptions.RequestException as e:
                print(f"Request exception: {e}\nRetrying...")
                time.sleep(sleep_time)
                continue

        print("Request failed after multiple retries.")
        return None

    except Exception as e:
        print(f"ERROR! - {e}\n")
        print_exc()
        return None
