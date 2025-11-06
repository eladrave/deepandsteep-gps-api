"""
Pydantic models for GPS track analysis API.
"""
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict
from enum import Enum


class Units(str, Enum):
    """Measurement units for output."""
    METRIC = "metric"
    IMPERIAL = "imperial"


class MapStyle(str, Enum):
    """Map rendering style options."""
    OSM = "osm"
    SATELLITE = "satellite"
    TERRAIN = "terrain"


class GpsFix(int, Enum):
    """GPS fix quality types."""
    NO_FIX = 0
    FIX_2D = 2
    FIX_3D = 3


class AnalysisConfig(BaseModel):
    """Configuration for track analysis."""
    model_config = ConfigDict(extra='forbid')
    
    units: Units = Field(default=Units.METRIC, description="Output units")
    smoothing_seconds: float = Field(default=1.0, ge=0.1, le=5.0, description="Smoothing window in seconds")
    min_fix_quality: Optional[List[int]] = Field(default=None, description="Allowed GPS fix values")
    max_hAcc_m: float = Field(default=20.0, gt=0, description="Maximum horizontal accuracy in meters")
    max_vAcc_m: float = Field(default=30.0, gt=0, description="Maximum vertical accuracy in meters")
    ignore_rows_before_takeoff_seconds: Optional[float] = Field(default=None, ge=0, description="Seconds to ignore before takeoff")
    map: Optional[Dict[str, Any]] = Field(default=None, description="Map configuration")


class EventDetails(BaseModel):
    """Details of a specific event during the jump."""
    time_utc: datetime
    alt_ft_MSL: Optional[float] = None
    alt_ft_AGL: Optional[float] = None
    alt_m_MSL: Optional[float] = None
    alt_m_AGL: Optional[float] = None
    lat: float
    lon: float
    confidence: Optional[float] = Field(default=1.0, ge=0, le=1)


class PatternPhase(BaseModel):
    """Landing pattern phase details."""
    downwind: Optional[EventDetails] = None
    base: Optional[EventDetails] = None
    final: Optional[EventDetails] = None
    
    
class JumpEvents(BaseModel):
    """All detected events during the jump."""
    exit: Optional[EventDetails] = None
    deployment: Optional[EventDetails] = None
    landing: Optional[EventDetails] = None
    pattern: Optional[PatternPhase] = None


class FreefallMetrics(BaseModel):
    """Metrics specific to freefall phase."""
    duration_s: float
    avg_vspeed_ft_s: Optional[float] = None
    max_vspeed_ft_s: Optional[float] = None
    avg_vspeed_m_s: Optional[float] = None
    max_vspeed_m_s: Optional[float] = None
    horiz_distance_miles: Optional[float] = None
    horiz_distance_km: Optional[float] = None


class CanopyMetrics(BaseModel):
    """Metrics specific to canopy phase."""
    duration_s: float
    avg_vspeed_ft_s: Optional[float] = None
    avg_vspeed_m_s: Optional[float] = None
    median_glide: float
    horiz_distance_miles: Optional[float] = None
    horiz_distance_km: Optional[float] = None


class JumpMetrics(BaseModel):
    """All computed metrics for the jump."""
    max_altitude_ft_MSL: Optional[float] = None
    max_altitude_ft_AGL: Optional[float] = None
    max_altitude_m_MSL: Optional[float] = None
    max_altitude_m_AGL: Optional[float] = None
    
    total_duration_s: float
    total_distance_miles: Optional[float] = None
    total_distance_km: Optional[float] = None
    
    freefall: Optional[FreefallMetrics] = None
    canopy: Optional[CanopyMetrics] = None
    
    avg_ground_speed_mph: Optional[float] = None
    max_ground_speed_mph: Optional[float] = None
    avg_ground_speed_kmh: Optional[float] = None
    max_ground_speed_kmh: Optional[float] = None


class QualityMetrics(BaseModel):
    """Quality and accuracy metrics for the track data."""
    median_hAcc_m: float
    median_vAcc_m: float
    median_sAcc_m: Optional[float] = None
    percentile_95_hAcc_m: float
    percentile_95_vAcc_m: float
    pct_3d_fix: float
    median_numSV: float
    anomalies: List[str] = Field(default_factory=list)
    notes: Optional[List[str]] = Field(default=None)


class AnalysisResult(BaseModel):
    """Complete analysis result for a GPS track."""
    summary: List[str]
    metrics: JumpMetrics
    events: JumpEvents
    quality: QualityMetrics
    geojson_path: Optional[str] = None
    map_png_path: Optional[str] = None
    map_html_path: Optional[str] = None
    config_used: AnalysisConfig
    processing_time_s: Optional[float] = None
    

class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    detail: Optional[str] = None
    missing_fields: Optional[List[str]] = None
    affected_rows: Optional[List[int]] = None