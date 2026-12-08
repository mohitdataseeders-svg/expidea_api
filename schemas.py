from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field


class PaginationInfo(BaseModel):
    currect_pages: int
    total_pages: int
    total_properties: int
    properties_per_page: int


class PLResponse(BaseModel):
    status: int
    message: str
    regionId: str
    hotels: Optional[dict[str, Any]] = None
    pagination_info: Optional[PaginationInfo] = None


class PDPResponse(BaseModel):
    """Response key "json" hai; pydantic mein `json` reserved naam jaisa hai isliye alias."""
    model_config = ConfigDict(populate_by_name=True)

    status: int
    message: str
    html: Optional[str] = None
    json_data: Optional[list[dict[str, Any]]] = Field(default=None, alias="json")
