"""
Phase detection for skydiving GPS tracks.
"""
import pandas as pd
import numpy as np
from typing import Optional, Dict, Tuple, List
from dataclasses import dataclass
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class PhaseThresholds:
    """Configurable thresholds for phase detection."""
    # Taxi/Aircraft thresholds
    taxi_max_ground_speed_ms: float = 2.57  # 5 knots
    taxi_max_alt_agl_m: float = 30.48  # 100 ft
    taxi_min_duration_s: float = 10
    
    # Climb thresholds  
    climb_min_vz_ms: float = 0.91  # 3 ft/s
    climb_min_duration_s: float = 10
    
    # Exit thresholds
    exit_min_vz_ms: float = -9.14  # -30 ft/s
    exit_min_alt_agl_m: float = 1524  # 5000 ft
    
    # Freefall thresholds
    freefall_min_vz_ms: float = 36.58  # 120 ft/s
    freefall_min_duration_s: float = 3
    freefall_max_gap_s: float = 1
    
    # Deployment thresholds
    deploy_vz_drop_pct: float = 0.5  # 50% drop in vz
    deploy_max_vz_ms: float = 27.43  # 90 ft/s after deployment
    deploy_stabilization_s: float = 5
    
    # Canopy thresholds
    canopy_min_vz_ms: float = 1.52  # 5 ft/s
    canopy_max_vz_ms: float = 12.19  # 40 ft/s
    
    # Pattern thresholds (altitudes in AGL)
    pattern_downwind_alt_m: Tuple[float, float] = (213.36, 304.8)  # 700-1000 ft
    pattern_base_alt_m: Tuple[float, float] = (152.4, 213.36)  # 500-700 ft
    pattern_final_alt_m: Tuple[float, float] = (0, 152.4)  # 0-500 ft
    pattern_turn_angle_deg: Tuple[float, float] = (70, 110)
    
    # Landing thresholds
    landing_max_alt_agl_m: float = 10
    landing_max_ground_speed_ms: float = 2
    landing_max_vz_ms: float = 1
    landing_min_duration_s: float = 5


class PhaseDetector:
    """Detect jump phases from GPS track data."""
    
    def __init__(self, thresholds: Optional[PhaseThresholds] = None):
        """Initialize with configurable thresholds."""
        self.thresholds = thresholds or PhaseThresholds()
        self.phases = {}
        self.anomalies = []
        
    def detect_all_phases(self, df: pd.DataFrame, ground_msl: float) -> Dict:
        """
        Detect all phases in the jump.
        
        Args:
            df: DataFrame with GPS track data
            ground_msl: Estimated ground level MSL
            
        Returns:
            Dictionary of detected phases
        """
        # Add AGL altitude column
        df['alt_agl'] = np.maximum(0, df['hMSL'] - ground_msl)
        
        # Detect phases in sequence
        self.phases = {
            'taxi': self._detect_taxi(df),
            'climb': self._detect_climb(df),
            'exit': self._detect_exit(df),
            'freefall': self._detect_freefall(df),
            'deployment': self._detect_deployment(df),
            'canopy': self._detect_canopy(df),
            'pattern': self._detect_pattern(df),
            'landing': self._detect_landing(df)
        }
        
        # Validate phase consistency
        self._validate_phases()
        
        return self.phases
        
    def _detect_taxi(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect taxi/aircraft phase at start."""
        # Look for low speed, low altitude at beginning
        mask = (
            (df['ground_speed'] < self.thresholds.taxi_max_ground_speed_ms) &
            (df['alt_agl'] < self.thresholds.taxi_max_alt_agl_m)
        )
        
        # Find contiguous taxi period at start
        if mask.iloc[:100].any():  # Check first 100 samples
            taxi_end_idx = (~mask).idxmax() if (~mask).any() else len(df) - 1
            taxi_duration = df.iloc[taxi_end_idx]['elapsed_time']
            
            if taxi_duration >= self.thresholds.taxi_min_duration_s:
                return {
                    'start_idx': 0,
                    'end_idx': taxi_end_idx,
                    'duration_s': taxi_duration,
                    'start_time': df.iloc[0]['time'],
                    'end_time': df.iloc[taxi_end_idx]['time']
                }
                
        return None
        
    def _detect_climb(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect climb phase."""
        # Look for sustained positive vertical speed
        mask = df['vz'] > self.thresholds.climb_min_vz_ms
        
        # Find longest contiguous climb period
        climb_periods = self._find_contiguous_periods(mask, df['elapsed_time'])
        
        for start_idx, end_idx, duration in climb_periods:
            if duration >= self.thresholds.climb_min_duration_s:
                return {
                    'start_idx': start_idx,
                    'end_idx': end_idx,
                    'duration_s': duration,
                    'start_time': df.iloc[start_idx]['time'],
                    'end_time': df.iloc[end_idx]['time'],
                    'start_alt_msl': df.iloc[start_idx]['hMSL'],
                    'end_alt_msl': df.iloc[end_idx]['hMSL'],
                    'avg_climb_rate_ms': df.iloc[start_idx:end_idx]['vz'].mean()
                }
                
        logger.warning("No clear climb phase detected")
        self.anomalies.append("Climb phase detection uncertain")
        return None
        
    def _detect_exit(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect exit moment."""
        if not self.phases.get('climb'):
            return None
            
        # Start looking after climb phase
        climb_end = self.phases['climb']['end_idx']
        search_df = df.iloc[climb_end:]
        
        # Exit criteria: high negative vz and high altitude
        mask = (
            (search_df['vz'] < self.thresholds.exit_min_vz_ms) &
            (search_df['alt_agl'] > self.thresholds.exit_min_alt_agl_m)
        )
        
        if mask.any():
            exit_idx = search_df.index[mask][0]
            
            # Check for ground speed spike (exit indicator)
            speed_variance = df.iloc[exit_idx-5:exit_idx+5]['ground_speed'].var()
            
            return {
                'idx': exit_idx,
                'time': df.iloc[exit_idx]['time'],
                'alt_msl': df.iloc[exit_idx]['hMSL'],
                'alt_agl': df.iloc[exit_idx]['alt_agl'],
                'lat': df.iloc[exit_idx]['lat'],
                'lon': df.iloc[exit_idx]['lon'],
                'vz': df.iloc[exit_idx]['vz'],
                'ground_speed_variance': speed_variance
            }
            
        logger.warning("No clear exit point detected")
        self.anomalies.append("Exit detection uncertain")
        return None
        
    def _detect_freefall(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect freefall phase."""
        if not self.phases.get('exit'):
            return None
            
        exit_idx = self.phases['exit']['idx']
        search_df = df.iloc[exit_idx:]
        
        # Freefall criteria: high vertical speed magnitude
        mask = search_df['vz'].abs() >= self.thresholds.freefall_min_vz_ms
        
        # Allow bridging small gaps
        mask = self._bridge_gaps(mask, search_df['elapsed_time'], 
                                 self.thresholds.freefall_max_gap_s)
        
        # Find longest freefall period
        periods = self._find_contiguous_periods(mask, search_df['elapsed_time'])
        
        for start_idx, end_idx, duration in periods:
            if duration >= self.thresholds.freefall_min_duration_s:
                ff_slice = df.iloc[start_idx:end_idx]
                return {
                    'start_idx': start_idx,
                    'end_idx': end_idx,
                    'duration_s': duration,
                    'start_time': df.iloc[start_idx]['time'],
                    'end_time': df.iloc[end_idx]['time'],
                    'start_alt_msl': df.iloc[start_idx]['hMSL'],
                    'end_alt_msl': df.iloc[end_idx]['hMSL'],
                    'avg_vz_ms': ff_slice['vz'].mean(),
                    'max_vz_ms': ff_slice['vz'].abs().max(),
                    'distance_m': ff_slice['distance_2d'].sum()
                }
                
        logger.warning("No clear freefall phase detected")
        self.anomalies.append("Freefall detection uncertain")
        return None
        
    def _detect_deployment(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect deployment event within freefall."""
        if not self.phases.get('freefall'):
            return None
            
        ff_start = self.phases['freefall']['start_idx']
        ff_end = self.phases['freefall']['end_idx']
        ff_df = df.iloc[ff_start:ff_end]
        
        # Look for rapid deceleration
        vz_abs = ff_df['vz'].abs()
        
        for i in range(len(ff_df) - 10):
            # Check for 50% drop in vz within 2 seconds
            current_vz = vz_abs.iloc[i]
            future_vz = vz_abs.iloc[i:i+10].min()
            
            if future_vz < current_vz * (1 - self.thresholds.deploy_vz_drop_pct):
                # Check if vz stays low
                post_deploy = ff_df.iloc[i+5:]
                if len(post_deploy) > 20:
                    if (post_deploy['vz'].abs() < self.thresholds.deploy_max_vz_ms).mean() > 0.8:
                        deploy_idx = ff_start + i
                        return {
                            'idx': deploy_idx,
                            'time': df.iloc[deploy_idx]['time'],
                            'alt_msl': df.iloc[deploy_idx]['hMSL'],
                            'alt_agl': df.iloc[deploy_idx]['alt_agl'],
                            'lat': df.iloc[deploy_idx]['lat'],
                            'lon': df.iloc[deploy_idx]['lon'],
                            'vz_before': current_vz,
                            'vz_after': future_vz
                        }
                        
        logger.warning("No clear deployment detected")
        self.anomalies.append("Deployment detection uncertain")
        return None
        
    def _detect_canopy(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect canopy flight phase."""
        if not self.phases.get('deployment'):
            return None
            
        deploy_idx = self.phases['deployment']['idx']
        search_df = df.iloc[deploy_idx:]
        
        # Canopy criteria: moderate vertical speed
        mask = (
            (search_df['vz'].abs() >= self.thresholds.canopy_min_vz_ms) &
            (search_df['vz'].abs() <= self.thresholds.canopy_max_vz_ms)
        )
        
        periods = self._find_contiguous_periods(mask, search_df['elapsed_time'])
        
        if periods:
            # Take the longest canopy period
            start_idx, end_idx, duration = max(periods, key=lambda x: x[2])
            canopy_slice = df.iloc[start_idx:end_idx]
            
            # Calculate glide ratio
            horiz_dist = canopy_slice['distance_2d'].sum()
            vert_dist = abs(canopy_slice['hMSL'].iloc[0] - canopy_slice['hMSL'].iloc[-1])
            glide_ratio = horiz_dist / vert_dist if vert_dist > 0 else 0
            
            return {
                'start_idx': start_idx,
                'end_idx': end_idx,
                'duration_s': duration,
                'start_time': df.iloc[start_idx]['time'],
                'end_time': df.iloc[end_idx]['time'],
                'start_alt_msl': df.iloc[start_idx]['hMSL'],
                'end_alt_msl': df.iloc[end_idx]['hMSL'],
                'avg_vz_ms': canopy_slice['vz'].mean(),
                'distance_m': horiz_dist,
                'glide_ratio': glide_ratio
            }
            
        return None
        
    def _detect_pattern(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect landing pattern phases."""
        if not self.phases.get('canopy'):
            return None
            
        canopy_start = self.phases['canopy']['start_idx']
        canopy_end = self.phases['canopy']['end_idx']
        pattern_df = df.iloc[canopy_start:canopy_end]
        
        pattern = {}
        
        # Detect downwind leg
        downwind_mask = (
            (pattern_df['alt_agl'] >= self.thresholds.pattern_downwind_alt_m[0]) &
            (pattern_df['alt_agl'] <= self.thresholds.pattern_downwind_alt_m[1])
        )
        
        if downwind_mask.any():
            downwind_idx = pattern_df.index[downwind_mask][len(pattern_df.index[downwind_mask])//2]
            pattern['downwind'] = {
                'idx': downwind_idx,
                'time': df.iloc[downwind_idx]['time'],
                'alt_agl': df.iloc[downwind_idx]['alt_agl'],
                'heading': df.iloc[downwind_idx]['heading']
            }
            
        # Detect base leg
        base_mask = (
            (pattern_df['alt_agl'] >= self.thresholds.pattern_base_alt_m[0]) &
            (pattern_df['alt_agl'] <= self.thresholds.pattern_base_alt_m[1])
        )
        
        if base_mask.any() and 'downwind' in pattern:
            base_idx = pattern_df.index[base_mask][len(pattern_df.index[base_mask])//2]
            heading_change = abs(df.iloc[base_idx]['heading'] - pattern['downwind']['heading'])
            
            if self.thresholds.pattern_turn_angle_deg[0] <= heading_change <= self.thresholds.pattern_turn_angle_deg[1]:
                pattern['base'] = {
                    'idx': base_idx,
                    'time': df.iloc[base_idx]['time'],
                    'alt_agl': df.iloc[base_idx]['alt_agl'],
                    'heading': df.iloc[base_idx]['heading'],
                    'turn_angle': heading_change
                }
                
        # Detect final approach
        final_mask = (
            (pattern_df['alt_agl'] >= self.thresholds.pattern_final_alt_m[0]) &
            (pattern_df['alt_agl'] <= self.thresholds.pattern_final_alt_m[1])
        )
        
        if final_mask.any():
            final_indices = pattern_df.index[final_mask]
            final_idx = final_indices[len(final_indices)//2]
            pattern['final'] = {
                'idx': final_idx,
                'time': df.iloc[final_idx]['time'],
                'alt_agl': df.iloc[final_idx]['alt_agl'],
                'heading': df.iloc[final_idx]['heading']
            }
            
        return pattern if pattern else None
        
    def _detect_landing(self, df: pd.DataFrame) -> Optional[Dict]:
        """Detect landing phase."""
        # Look for low altitude, low speed at end
        mask = (
            (df['alt_agl'] < self.thresholds.landing_max_alt_agl_m) &
            (df['ground_speed'] < self.thresholds.landing_max_ground_speed_ms) &
            (df['vz'].abs() < self.thresholds.landing_max_vz_ms)
        )
        
        # Find landing in last portion of track
        last_portion = int(len(df) * 0.7)
        landing_search = df.iloc[last_portion:]
        landing_mask = mask.iloc[last_portion:]
        
        if landing_mask.any():
            # Find first landing condition met
            landing_start = landing_search.index[landing_mask][0]
            landing_df = df.iloc[landing_start:]
            
            # Check duration
            if len(landing_df) * 0.25 >= self.thresholds.landing_min_duration_s:  # Assuming ~4Hz
                return {
                    'idx': landing_start,
                    'time': df.iloc[landing_start]['time'],
                    'alt_msl': df.iloc[landing_start]['hMSL'],
                    'alt_agl': df.iloc[landing_start]['alt_agl'],
                    'lat': df.iloc[landing_start]['lat'],
                    'lon': df.iloc[landing_start]['lon'],
                    'ground_speed': df.iloc[landing_start]['ground_speed']
                }
                
        logger.warning("No clear landing detected")
        self.anomalies.append("Landing detection uncertain")
        return None
        
    def _find_contiguous_periods(self, mask: pd.Series, elapsed_time: pd.Series) -> List[Tuple[int, int, float]]:
        """Find contiguous True periods in a boolean mask."""
        periods = []
        start_idx = None
        
        for i in range(len(mask)):
            if mask.iloc[i] and start_idx is None:
                start_idx = mask.index[i]
            elif not mask.iloc[i] and start_idx is not None:
                end_idx = mask.index[i-1]
                duration = elapsed_time.iloc[i-1] - elapsed_time.loc[start_idx]
                periods.append((start_idx, end_idx, duration))
                start_idx = None
                
        # Handle case where mask ends while True
        if start_idx is not None:
            end_idx = mask.index[-1]
            duration = elapsed_time.iloc[-1] - elapsed_time.loc[start_idx]
            periods.append((start_idx, end_idx, duration))
            
        return periods
        
    def _bridge_gaps(self, mask: pd.Series, elapsed_time: pd.Series, max_gap_s: float) -> pd.Series:
        """Bridge small gaps in a boolean mask."""
        bridged = mask.copy()
        
        for i in range(1, len(mask) - 1):
            if not mask.iloc[i] and mask.iloc[i-1] and mask.iloc[i+1]:
                gap_duration = elapsed_time.iloc[i+1] - elapsed_time.iloc[i-1]
                if gap_duration <= max_gap_s:
                    bridged.iloc[i] = True
                    
        return bridged
        
    def _validate_phases(self):
        """Validate detected phases for consistency."""
        # Check phase ordering
        expected_order = ['taxi', 'climb', 'exit', 'freefall', 'deployment', 'canopy', 'landing']
        
        prev_time = None
        for phase_name in expected_order:
            if phase_name in self.phases and self.phases[phase_name]:
                phase = self.phases[phase_name]
                
                if 'time' in phase:
                    current_time = phase['time']
                elif 'start_time' in phase:
                    current_time = phase['start_time']
                else:
                    continue
                    
                if prev_time and current_time < prev_time:
                    self.anomalies.append(f"Phase ordering issue: {phase_name} occurs before previous phase")
                    
                prev_time = current_time