"""
CSV parser for Deep & Steep GPS track data.
"""
import pandas as pd
import numpy as np
from typing import Optional, List, Tuple
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class TrackParser:
    """Parser for Deep & Steep GPS track CSV files."""
    
    REQUIRED_COLUMNS = [
        'time', 'lat', 'lon', 'hMSL', 
        'velN', 'velE', 'velD',
        'hAcc', 'vAcc', 'gpsFix', 'numSV'
    ]
    
    OPTIONAL_COLUMNS = [
        'sAcc', 'heading', 'headAcc'
    ]
    
    def __init__(self, config: dict):
        """Initialize parser with configuration."""
        self.config = config
        self.max_hAcc = config.get('max_hAcc_m', 20.0)
        self.max_vAcc = config.get('max_vAcc_m', 30.0)
        self.min_fix_quality = config.get('min_fix_quality', [3])  # Default to 3D fix only
        
    def parse_csv(self, filepath: str) -> pd.DataFrame:
        """
        Parse CSV file and validate schema.
        
        Args:
            filepath: Path to CSV file
            
        Returns:
            Parsed DataFrame with validated columns
            
        Raises:
            ValueError: If required columns are missing or data is invalid
        """
        try:
            # Read CSV, skip unit row (row 2)
            df = pd.read_csv(filepath, skiprows=[1])
            
            # Validate required columns
            missing_cols = set(self.REQUIRED_COLUMNS) - set(df.columns)
            if missing_cols:
                raise ValueError(f"Missing required columns: {missing_cols}")
                
            # Parse timestamp column
            df['time'] = pd.to_datetime(df['time'], format='ISO8601')
            
            # Convert numeric columns
            numeric_cols = ['lat', 'lon', 'hMSL', 'velN', 'velE', 'velD',
                          'hAcc', 'vAcc', 'gpsFix', 'numSV']
            for col in numeric_cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
                    
            # Handle optional columns
            for col in self.OPTIONAL_COLUMNS:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
                else:
                    df[col] = np.nan
                    
            # Drop rows with non-finite essential values
            essential_cols = ['lat', 'lon', 'hMSL']
            df = df.dropna(subset=essential_cols)
            
            if df.empty:
                raise ValueError("No valid data rows after dropping non-finite values")
                
            # Sort by time and reset index
            df = df.sort_values('time').reset_index(drop=True)
            
            # Check for time monotonicity
            time_diffs = df['time'].diff()
            if (time_diffs < pd.Timedelta(0)).any():
                logger.warning("Non-monotonic timestamps detected, sorting applied")
                
            return df
            
        except Exception as e:
            logger.error(f"Error parsing CSV: {str(e)}")
            raise
            
    def apply_accuracy_filters(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
        """
        Apply accuracy-based filtering to the data.
        
        Args:
            df: Input DataFrame
            
        Returns:
            Tuple of (filtered DataFrame, list of anomalies detected)
        """
        anomalies = []
        initial_count = len(df)
        
        # Filter by horizontal accuracy
        if 'hAcc' in df.columns:
            bad_hAcc = df['hAcc'] > self.max_hAcc
            if bad_hAcc.any():
                anomalies.append(f"{bad_hAcc.sum()} rows with hAcc > {self.max_hAcc}m")
                df = df[~bad_hAcc]
                
        # Filter by vertical accuracy
        if 'vAcc' in df.columns:
            bad_vAcc = df['vAcc'] > self.max_vAcc
            if bad_vAcc.any():
                anomalies.append(f"{bad_vAcc.sum()} rows with vAcc > {self.max_vAcc}m")
                df = df[~bad_vAcc]
                
        # Filter by GPS fix quality
        if self.min_fix_quality and 'gpsFix' in df.columns:
            valid_fix = df['gpsFix'].isin(self.min_fix_quality)
            if not valid_fix.all():
                anomalies.append(f"{(~valid_fix).sum()} rows with insufficient GPS fix quality")
                df = df[valid_fix]
                
        # Check for time gaps
        time_gaps = df['time'].diff()
        large_gaps = time_gaps > pd.Timedelta(seconds=2)
        if large_gaps.any():
            gap_indices = df.index[large_gaps].tolist()
            for idx in gap_indices:
                gap_seconds = time_gaps.iloc[idx].total_seconds()
                anomalies.append(f"{gap_seconds:.1f}s gap at index {idx}")
                
        final_count = len(df)
        if final_count < initial_count:
            logger.info(f"Filtered {initial_count - final_count} rows based on accuracy criteria")
            
        return df.reset_index(drop=True), anomalies
        
    def compute_derived_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Compute derived values from raw GPS data.
        
        Args:
            df: Input DataFrame
            
        Returns:
            DataFrame with additional computed columns
        """
        # Compute ground speed (horizontal speed)
        df['ground_speed'] = np.sqrt(df['velN']**2 + df['velE']**2)
        
        # Compute vertical speed (positive = up)
        df['vz'] = -df['velD']  # Negate because velD is positive down
        
        # Compute course from velocity if heading is poor quality
        df['course'] = np.degrees(np.arctan2(df['velE'], df['velN'])) % 360
        
        # Use computed course if heading is missing or has poor accuracy
        if 'headAcc' in df.columns:
            poor_heading = (df['headAcc'] > 5) | df['heading'].isna()
            df.loc[poor_heading, 'heading'] = df.loc[poor_heading, 'course']
        else:
            df['heading'] = df['course']
            
        # Compute time since start
        df['elapsed_time'] = (df['time'] - df['time'].iloc[0]).dt.total_seconds()
        
        # Compute distance traveled between points
        df['distance_2d'] = self._compute_distances(df)
        
        return df
        
    def _compute_distances(self, df: pd.DataFrame) -> pd.Series:
        """
        Compute horizontal distances between consecutive points.
        
        Args:
            df: DataFrame with lat/lon columns
            
        Returns:
            Series of distances in meters
        """
        # Haversine formula for distance calculation
        R = 6371000  # Earth radius in meters
        
        lat1 = np.radians(df['lat'].iloc[:-1].values)
        lat2 = np.radians(df['lat'].iloc[1:].values)
        lon1 = np.radians(df['lon'].iloc[:-1].values)
        lon2 = np.radians(df['lon'].iloc[1:].values)
        
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        
        a = np.sin(dlat/2)**2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon/2)**2
        c = 2 * np.arcsin(np.sqrt(a))
        distances = R * c
        
        # Add 0 for first point
        return pd.Series([0] + distances.tolist(), index=df.index)
        
    def estimate_ground_level(self, df: pd.DataFrame) -> float:
        """
        Estimate ground level MSL from landing phase data.
        
        Args:
            df: DataFrame with GPS data
            
        Returns:
            Estimated ground MSL in meters
        """
        # Find potential landing phase: low speed, low altitude change
        low_speed = df['ground_speed'] < 2.0  # < 2 m/s horizontal
        low_vz = df['vz'].abs() < 1.0  # < 1 m/s vertical
        
        # Look for landing in last 20% of track
        last_portion = int(len(df) * 0.8)
        landing_candidates = df.iloc[last_portion:][low_speed & low_vz]
        
        if len(landing_candidates) >= 20:
            # Use trimmed mean of lowest 20 seconds
            ground_altitudes = landing_candidates.nsmallest(20, 'hMSL')['hMSL']
            ground_msl = ground_altitudes.mean()
            logger.info(f"Ground MSL estimated from landing phase: {ground_msl:.1f}m")
        else:
            # Fallback: use median of lowest 60 seconds of data
            samples_per_60s = min(60, len(df) // 10)
            ground_msl = df.nsmallest(samples_per_60s, 'hMSL')['hMSL'].median()
            logger.warning(f"Ground MSL estimated from lowest points: {ground_msl:.1f}m")
            
        return ground_msl