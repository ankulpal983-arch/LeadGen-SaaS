"""
LeadGen SaaS - Prospector Agent
Uses SerpApi to find businesses from Google Maps
"""

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from backend.config import settings
from backend.config.logger import get_logger

logger = get_logger(__name__)


@dataclass
class BusinessInfo:
    """Business information from Google Maps."""
    name: str
    address: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    category: Optional[str] = None
    place_id: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    hours: Optional[Dict[str, str]] = None
    photos: List[str] = field(default_factory=list)
    raw_data: Optional[Dict[str, Any]] = None


class ProspectorAgent:
    """
    Agent responsible for finding businesses using SerpApi (Google Maps).
    
    Features:
    - Searches Google Maps for businesses by niche and location
    - Extracts business details (name, address, phone, website, rating)
    - Handles pagination for large result sets
    - Implements retry logic for API failures
    """

    def __init__(self):
        """Initialize the Prospector Agent."""
        self.api_key = settings.SERPAPI_KEY
        self.base_url = "https://serpapi.com/search"
        self.max_results_per_request = 20  # SerpApi limit
        logger.info("ProspectorAgent initialized")

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, asyncio.TimeoutError)),
        stop=stop_after_attempt(settings.MAX_RETRIES),
        wait=wait_exponential(multiplier=settings.RETRY_DELAY_SECONDS, min=2, max=10),
        reraise=True,
    )
    async def _make_request(
        self,
        client: httpx.AsyncClient,
        params: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Make a request to SerpApi with retry logic."""
        try:
            response = await client.get(
                self.base_url,
                params=params,
                timeout=30.0,
            )
            response.raise_for_status()
            return response.json()
            
        except httpx.HTTPStatusError as e:
            logger.error(
                "SerpApi HTTP error",
                status_code=e.response.status_code,
                response=e.response.text[:500],
            )
            raise
        except Exception as e:
            logger.error("SerpApi request failed", error=str(e))
            raise

    def _parse_business(self, result: Dict[str, Any]) -> Optional[BusinessInfo]:
        """Parse a single business result from SerpApi response."""
        try:
            # Extract basic info
            name = result.get("title") or result.get("name")
            if not name:
                return None

            # Parse rating
            rating = None
            rating_text = result.get("rating")
            if rating_text:
                try:
                    rating = float(rating_text)
                except (ValueError, TypeError):
                    pass

            # Parse review count
            review_count = None
            reviews_text = result.get("reviews")
            if reviews_text:
                # Extract number from "1,234 reviews"
                match = re.search(r'([\d,]+)', str(reviews_text))
                if match:
                    try:
                        review_count = int(match.group(1).replace(',', ''))
                    except ValueError:
                        pass

            # Extract coordinates from gps_coordinates
            latitude = None
            longitude = None
            gps = result.get("gps_coordinates", {})
            if gps:
                latitude = gps.get("latitude")
                longitude = gps.get("longitude")

            return BusinessInfo(
                name=name.strip(),
                address=result.get("address"),
                phone=result.get("phone"),
                website=result.get("website") or result.get("link"),
                rating=rating,
                review_count=review_count,
                category=result.get("type") or result.get("category"),
                place_id=result.get("place_id"),
                latitude=latitude,
                longitude=longitude,
                hours=result.get("hours"),
                photos=result.get("photos", []),
                raw_data=result,
            )
            
        except Exception as e:
            logger.warning("Failed to parse business result", error=str(e))
            return None

    async def search_businesses(
        self,
        niche: str,
        location: str,
        max_results: int = 50,
    ) -> List[BusinessInfo]:
        """
        Search for businesses using Google Maps via SerpApi.
        
        Args:
            niche: Business category/niche (e.g., "plumbers", "restaurants")
            location: Location (e.g., "New York, NY", "London, UK")
            max_results: Maximum number of results to return
            
        Returns:
            List of BusinessInfo objects
        """
        logger.info(
            "Starting business search",
            niche=niche,
            location=location,
            max_results=max_results,
        )

        if not self.api_key:
            logger.error("SerpApi key not configured")
            raise ValueError("SerpApi key is required")

        businesses: List[BusinessInfo] = []
        next_page_token: Optional[str] = None
        pages_fetched = 0
        max_pages = (max_results + self.max_results_per_request - 1) // self.max_results_per_request

        async with httpx.AsyncClient() as client:
            while len(businesses) < max_results and pages_fetched < max_pages:
                # Build request parameters
                params: Dict[str, Any] = {
                    "engine": "google_maps",
                    "q": f"{niche} in {location}",
                    "api_key": self.api_key,
                    "hl": "en",
                    "type": "search",
                }

                # Add pagination token if available
                if next_page_token:
                    params["start"] = len(businesses)
                    params["ll"] = f"@{next_page_token}"

                try:
                    data = await self._make_request(client, params)
                    
                    # Extract local results
                    local_results = data.get("local_results", [])
                    if not local_results:
                        # Try alternative result structure
                        local_results = data.get("place_results", [])
                        if local_results and not isinstance(local_results, list):
                            local_results = [local_results]

                    logger.debug(
                        "Received results from SerpApi",
                        count=len(local_results),
                        page=pages_fetched + 1,
                    )

                    # Parse each result
                    for result in local_results:
                        if len(businesses) >= max_results:
                            break
                            
                        business = self._parse_business(result)
                        if business:
                            businesses.append(business)

                    # Check for next page
                    serpapi_pagination = data.get("serpapi_pagination", {})
                    next_page_token = serpapi_pagination.get("next_page_token")
                    
                    if not next_page_token or not local_results:
                        logger.info("No more pages available")
                        break

                    pages_fetched += 1
                    
                    # Rate limiting - be nice to the API
                    if pages_fetched < max_pages and len(businesses) < max_results:
                        await asyncio.sleep(1)

                except Exception as e:
                    logger.error(
                        "Search failed",
                        error=str(e),
                        page=pages_fetched + 1,
                    )
                    # Continue with what we have
                    break

        logger.info(
            "Business search completed",
            found=len(businesses),
            requested=max_results,
        )
        return businesses

    async def get_place_details(self, place_id: str) -> Optional[BusinessInfo]:
        """
        Get detailed information about a specific place.
        
        Args:
            place_id: Google Maps place ID
            
        Returns:
            BusinessInfo with detailed data
        """
        logger.info("Fetching place details", place_id=place_id)

        if not self.api_key:
            raise ValueError("SerpApi key is required")

        params = {
            "engine": "google_maps",
            "type": "place",
            "place_id": place_id,
            "api_key": self.api_key,
            "hl": "en",
        }

        async with httpx.AsyncClient() as client:
            try:
                data = await self._make_request(client, params)
                place_results = data.get("place_results", {})
                
                if place_results:
                    return self._parse_business(place_results)
                    
            except Exception as e:
                logger.error("Failed to get place details", error=str(e), place_id=place_id)
                
        return None

    def validate_niche(self, niche: str) -> str:
        """Validate and clean niche input."""
        cleaned = niche.strip()
        if len(cleaned) < 2:
            raise ValueError("Niche must be at least 2 characters long")
        if len(cleaned) > 100:
            raise ValueError("Niche must be at most 100 characters long")
        return cleaned

    def validate_location(self, location: str) -> str:
        """Validate and clean location input."""
        cleaned = location.strip()
        if len(cleaned) < 2:
            raise ValueError("Location must be at least 2 characters long")
        if len(cleaned) > 100:
            raise ValueError("Location must be at most 100 characters long")
        return cleaned
