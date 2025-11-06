"""
Main analyzer for GPS track data.
"""
import pandas as pd
import numpy as np
from typing import Dict, Optional, List, Tuple
import time
import logging
from pathlib import Path
import json
import geojson
from scipy.signal import savgol_filter

from app.core.parser import TrackParser
from app.core.phase_detector import PhaseDetector, PhaseThresholds
from app.core.map_generator import MapGenerator
from app.api.models import (
    AnalysisConfig, AnalysisResult, JumpMetrics, JumpEvents,
    EventDetails, PatternPhase, FreefallMetrics, CanopyMetrics,
    QualityMetrics, Units
)

logger = logging.getLogger(__name__)


class TrackAnalyzer:
    """Main analyzer for GPS track data."""
    
    # Conversion factors
    M_TO_FT = 3.28084
    MS_TO_FTS = 3.28084
    MS_TO_MPH = 2.23694
    MS_TO_KMH = 3.6
    M_TO_MILES = 0.000621371
    M_TO_KM = 0.001
    
    def __init__(self, config: AnalysisConfig):
        """Initialize analyzer with configuration."""
        self.config = config
        self.parser = TrackParser(config.model_dump())
        self.detector = PhaseDetector()
        self.map_generator = MapGenerator()
        self.df = None
        self.ground_msl = None
        self.phases = None
        self.anomalies = []
        
    def analyze(self, csv_path: str) -> AnalysisResult:
        """
        Analyze GPS track from CSV file.
        
        Args:
            csv_path: Path to CSV file
            
        Returns:
            Complete analysis result
        """
        start_time = time.time()
        
        try:
            # Parse and clean data
            self.df = self.parser.parse_csv(csv_path)
            self.df, parse_anomalies = self.parser.apply_accuracy_filters(self.df)
            self.anomalies.extend(parse_anomalies)
            
            # Compute derived values
            self.df = self.parser.compute_derived_values(self.df)
            
            # Apply smoothing if configured
            if self.config.smoothing_seconds > 0:
                self.df = self._apply_smoothing(self.df)
                
            # Estimate ground level
            self.ground_msl = self.parser.estimate_ground_level(self.df)
            
            # Detect phases
            self.phases = self.detector.detect_all_phases(self.df, self.ground_msl)
            self.anomalies.extend(self.detector.anomalies)
            
            # Compute metrics
            metrics = self._compute_metrics()
            
            # Format events
            events = self._format_events()
            
            # Compute quality metrics
            quality = self._compute_quality_metrics()
            
            # Generate summary
            summary = self._generate_summary(metrics, events)
            
            # Generate maps and GeoJSON
            geojson_path, map_png_path, map_html_path = self._generate_visualizations(csv_path)
            
            processing_time = time.time() - start_time
            
            return AnalysisResult(
                summary=summary,
                metrics=metrics,
                events=events,
                quality=quality,
                geojson_path=geojson_path,
                map_png_path=map_png_path,
                map_html_path=map_html_path,
                config_used=self.config,
                processing_time_s=processing_time
            )
            
        except Exception as e:
            logger.error(f"Analysis failed: {str(e)}")
            raise
            
    def _apply_smoothing(self, df: pd.DataFrame) -> pd.DataFrame:
        """Apply smoothing to altitude and vertical speed."""
        window_size = int(self.config.smoothing_seconds * 4)  # Assuming ~4Hz
        if window_size < 3:
            window_size = 3
        if window_size % 2 == 0:
            window_size += 1
            
        # Apply Savitzky-Golay filter for smoothing
        if len(df) > window_size:
            df['hMSL_smooth'] = savgol_filter(df['hMSL'], window_size, 2)
            df['vz_smooth'] = savgol_filter(df['vz'], window_size, 2)
            
            # Use smoothed values
            df['hMSL'] = df['hMSL_smooth']
            df['vz'] = df['vz_smooth']
            
        return df
        
    def _compute_metrics(self) -> JumpMetrics:
        """Compute all jump metrics."""
        # Max altitudes
        max_alt_msl = self.df['hMSL'].max()
        max_alt_agl = max_alt_msl - self.ground_msl
        
        # Total duration and distance
        total_duration = self.df['elapsed_time'].max()
        total_distance = self.df['distance_2d'].sum()
        
        # Ground speeds
        avg_ground_speed = self.df['ground_speed'].mean()
        max_ground_speed = self.df['ground_speed'].max()
        
        # Freefall metrics
        freefall_metrics = None
        if self.phases.get('freefall'):
            ff_phase = self.phases['freefall']
            ff_df = self.df.iloc[ff_phase['start_idx']:ff_phase['end_idx']]
            
            freefall_metrics = FreefallMetrics(
                duration_s=ff_phase['duration_s'],
                avg_vspeed_m_s=abs(ff_phase['avg_vz_ms']),
                max_vspeed_m_s=ff_phase['max_vz_ms'],
                horiz_distance_km=ff_phase['distance_m'] * self.M_TO_KM
            )
            
            # Add imperial units if needed
            if self.config.units == Units.IMPERIAL:
                freefall_metrics.avg_vspeed_ft_s = abs(ff_phase['avg_vz_ms']) * self.MS_TO_FTS
                freefall_metrics.max_vspeed_ft_s = ff_phase['max_vz_ms'] * self.MS_TO_FTS
                freefall_metrics.horiz_distance_miles = ff_phase['distance_m'] * self.M_TO_MILES
                
        # Canopy metrics
        canopy_metrics = None
        if self.phases.get('canopy'):
            canopy_phase = self.phases['canopy']
            
            canopy_metrics = CanopyMetrics(
                duration_s=canopy_phase['duration_s'],
                avg_vspeed_m_s=abs(canopy_phase['avg_vz_ms']),
                median_glide=canopy_phase['glide_ratio'],
                horiz_distance_km=canopy_phase['distance_m'] * self.M_TO_KM
            )
            
            # Add imperial units if needed
            if self.config.units == Units.IMPERIAL:
                canopy_metrics.avg_vspeed_ft_s = abs(canopy_phase['avg_vz_ms']) * self.MS_TO_FTS
                canopy_metrics.horiz_distance_miles = canopy_phase['distance_m'] * self.M_TO_MILES
                
        # Build metrics object
        metrics = JumpMetrics(
            total_duration_s=total_duration,
            freefall=freefall_metrics,
            canopy=canopy_metrics
        )
        
        # Add unit-specific values
        if self.config.units == Units.IMPERIAL:
            metrics.max_altitude_ft_MSL = max_alt_msl * self.M_TO_FT
            metrics.max_altitude_ft_AGL = max_alt_agl * self.M_TO_FT
            metrics.total_distance_miles = total_distance * self.M_TO_MILES
            metrics.avg_ground_speed_mph = avg_ground_speed * self.MS_TO_MPH
            metrics.max_ground_speed_mph = max_ground_speed * self.MS_TO_MPH
        else:
            metrics.max_altitude_m_MSL = max_alt_msl
            metrics.max_altitude_m_AGL = max_alt_agl
            metrics.total_distance_km = total_distance * self.M_TO_KM
            metrics.avg_ground_speed_kmh = avg_ground_speed * self.MS_TO_KMH
            metrics.max_ground_speed_kmh = max_ground_speed * self.MS_TO_KMH
            
        return metrics
        
    def _format_events(self) -> JumpEvents:
        """Format detected phases into events."""
        events = JumpEvents()
        
        # Exit event
        if self.phases.get('exit'):
            exit_phase = self.phases['exit']
            exit_event = EventDetails(
                time_utc=exit_phase['time'],
                lat=exit_phase['lat'],
                lon=exit_phase['lon']
            )
            
            if self.config.units == Units.IMPERIAL:
                exit_event.alt_ft_MSL = exit_phase['alt_msl'] * self.M_TO_FT
                exit_event.alt_ft_AGL = exit_phase['alt_agl'] * self.M_TO_FT
            else:
                exit_event.alt_m_MSL = exit_phase['alt_msl']
                exit_event.alt_m_AGL = exit_phase['alt_agl']
                
            events.exit = exit_event
            
        # Deployment event
        if self.phases.get('deployment'):
            deploy_phase = self.phases['deployment']
            deploy_event = EventDetails(
                time_utc=deploy_phase['time'],
                lat=deploy_phase['lat'],
                lon=deploy_phase['lon']
            )
            
            if self.config.units == Units.IMPERIAL:
                deploy_event.alt_ft_MSL = deploy_phase['alt_msl'] * self.M_TO_FT
                deploy_event.alt_ft_AGL = deploy_phase['alt_agl'] * self.M_TO_FT
            else:
                deploy_event.alt_m_MSL = deploy_phase['alt_msl']
                deploy_event.alt_m_AGL = deploy_phase['alt_agl']
                
            events.deployment = deploy_event
            
        # Landing event
        if self.phases.get('landing'):
            landing_phase = self.phases['landing']
            landing_event = EventDetails(
                time_utc=landing_phase['time'],
                lat=landing_phase['lat'],
                lon=landing_phase['lon']
            )
            
            if self.config.units == Units.IMPERIAL:
                landing_event.alt_ft_MSL = landing_phase['alt_msl'] * self.M_TO_FT
                landing_event.alt_ft_AGL = landing_phase['alt_agl'] * self.M_TO_FT
            else:
                landing_event.alt_m_MSL = landing_phase['alt_msl']
                landing_event.alt_m_AGL = landing_phase['alt_agl']
                
            events.landing = landing_event
            
        # Pattern phases
        if self.phases.get('pattern'):
            pattern_data = self.phases['pattern']
            pattern = PatternPhase()
            
            for phase_name in ['downwind', 'base', 'final']:
                if phase_name in pattern_data:
                    phase_info = pattern_data[phase_name]
                    phase_event = EventDetails(
                        time_utc=phase_info['time'],
                        lat=self.df.iloc[phase_info['idx']]['lat'],
                        lon=self.df.iloc[phase_info['idx']]['lon']
                    )
                    
                    if self.config.units == Units.IMPERIAL:
                        phase_event.alt_ft_AGL = phase_info['alt_agl'] * self.M_TO_FT
                    else:
                        phase_event.alt_m_AGL = phase_info['alt_agl']
                        
                    setattr(pattern, phase_name, phase_event)
                    
            events.pattern = pattern
            
        return events
        
    def _compute_quality_metrics(self) -> QualityMetrics:
        """Compute quality and accuracy metrics."""
        # Accuracy statistics
        median_hAcc = self.df['hAcc'].median()
        median_vAcc = self.df['vAcc'].median()
        median_sAcc = self.df['sAcc'].median() if 'sAcc' in self.df.columns else None
        
        percentile_95_hAcc = self.df['hAcc'].quantile(0.95)
        percentile_95_vAcc = self.df['vAcc'].quantile(0.95)
        
        # Fix quality
        pct_3d_fix = (self.df['gpsFix'] == 3).mean()
        median_numSV = self.df['numSV'].median()
        
        return QualityMetrics(
            median_hAcc_m=median_hAcc,
            median_vAcc_m=median_vAcc,
            median_sAcc_m=median_sAcc,
            percentile_95_hAcc_m=percentile_95_hAcc,
            percentile_95_vAcc_m=percentile_95_vAcc,
            pct_3d_fix=pct_3d_fix,
            median_numSV=median_numSV,
            anomalies=self.anomalies
        )
        
    def _generate_summary(self, metrics: JumpMetrics, events: JumpEvents) -> List[str]:
        """Generate human-readable summary."""
        summary = []
        
        # Exit summary
        if events.exit:
            if self.config.units == Units.IMPERIAL:
                summary.append(
                    f"Exit at {events.exit.time_utc.strftime('%H:%M:%S')}Z, "
                    f"{events.exit.alt_ft_MSL:.0f} ft MSL ({events.exit.alt_ft_AGL:.0f} ft AGL)."
                )
            else:
                summary.append(
                    f"Exit at {events.exit.time_utc.strftime('%H:%M:%S')}Z, "
                    f"{events.exit.alt_m_MSL:.0f} m MSL ({events.exit.alt_m_AGL:.0f} m AGL)."
                )
                
        # Deployment summary
        if events.deployment:
            if self.config.units == Units.IMPERIAL:
                summary.append(
                    f"Deployment at {events.deployment.time_utc.strftime('%H:%M:%S')}Z, "
                    f"{events.deployment.alt_ft_MSL:.0f} ft MSL ({events.deployment.alt_ft_AGL:.0f} ft AGL)."
                )
            else:
                summary.append(
                    f"Deployment at {events.deployment.time_utc.strftime('%H:%M:%S')}Z, "
                    f"{events.deployment.alt_m_MSL:.0f} m MSL ({events.deployment.alt_m_AGL:.0f} m AGL)."
                )
                
        # Freefall summary
        if metrics.freefall:
            if self.config.units == Units.IMPERIAL:
                summary.append(
                    f"Freefall {metrics.freefall.duration_s:.1f} s, "
                    f"avg vertical {metrics.freefall.avg_vspeed_ft_s:.0f} ft/s, "
                    f"max {metrics.freefall.max_vspeed_ft_s:.0f} ft/s."
                )
            else:
                summary.append(
                    f"Freefall {metrics.freefall.duration_s:.1f} s, "
                    f"avg vertical {metrics.freefall.avg_vspeed_m_s:.1f} m/s, "
                    f"max {metrics.freefall.max_vspeed_m_s:.1f} m/s."
                )
                
        # Canopy summary
        if metrics.canopy:
            if self.config.units == Units.IMPERIAL:
                summary.append(
                    f"Canopy {int(metrics.canopy.duration_s // 60)} min {int(metrics.canopy.duration_s % 60)} s, "
                    f"avg vertical {metrics.canopy.avg_vspeed_ft_s:.0f} ft/s, "
                    f"median glide {metrics.canopy.median_glide:.1f}:1."
                )
            else:
                summary.append(
                    f"Canopy {int(metrics.canopy.duration_s // 60)} min {int(metrics.canopy.duration_s % 60)} s, "
                    f"avg vertical {metrics.canopy.avg_vspeed_m_s:.1f} m/s, "
                    f"median glide {metrics.canopy.median_glide:.1f}:1."
                )
                
        return summary
        
    def _generate_visualizations(self, csv_path: str) -> Tuple[str, str, str]:
        """Generate GeoJSON and map visualizations."""
        base_name = Path(csv_path).stem
        
        # Generate maps and GeoJSON
        geojson_path, map_png_path, map_html_path = self.map_generator.generate_all(
            self.df, 
            self.phases,
            self._get_events_dict(),
            base_name,
            self.config.units.value
        )
        
        return geojson_path, map_png_path, map_html_path
    
    def _get_events_dict(self) -> Dict:
        """Convert events to dictionary format for map generator."""
        events = {}
        
        if self.phases.get('exit'):
            events['exit'] = self.phases['exit']
            
        if self.phases.get('deployment'):
            events['deployment'] = self.phases['deployment']
            
        if self.phases.get('landing'):
            events['landing'] = self.phases['landing']
            
        if self.phases.get('pattern'):
            events['pattern'] = self.phases['pattern']
            
        return events
