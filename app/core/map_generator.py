"""
Map generation for GPS track visualization.
"""
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import pandas as pd
import numpy as np
import folium
from folium import plugins
import geojson

logger = logging.getLogger(__name__)


class MapGenerator:
    """Generate maps and GeoJSON for GPS tracks."""
    
    def __init__(self, output_dir: str = "tracks"):
        """Initialize map generator."""
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        
    def generate_all(self, df: pd.DataFrame, phases: Dict, 
                     events: Dict, base_name: str,
                     units: str = "metric") -> Tuple[str, str, str]:
        """
        Generate all map outputs.
        
        Args:
            df: DataFrame with GPS track data
            phases: Detected phases dictionary
            events: Formatted events dictionary
            base_name: Base filename for outputs
            units: Display units (metric/imperial)
            
        Returns:
            Tuple of (geojson_path, png_path, html_path)
        """
        # Generate GeoJSON
        geojson_path = self.generate_geojson(df, phases, events, base_name)
        
        # Generate interactive HTML map
        html_path = self.generate_html_map(df, phases, events, base_name, units)
        
        # PNG generation would require additional libraries (matplotlib/PIL)
        # For now, return None for PNG
        png_path = None
        
        return geojson_path, png_path, html_path
        
    def generate_geojson(self, df: pd.DataFrame, phases: Dict, 
                        events: Dict, base_name: str) -> str:
        """
        Generate GeoJSON file for the track.
        
        Args:
            df: DataFrame with GPS track data
            phases: Detected phases dictionary
            events: Formatted events dictionary
            base_name: Base filename
            
        Returns:
            Path to generated GeoJSON file
        """
        features = []
        
        # Create LineString for the full track
        coordinates = []
        properties_list = []
        
        for idx, row in df.iterrows():
            coordinates.append([row['lon'], row['lat'], row['hMSL']])
            properties_list.append({
                'time': row['time'].isoformat() if pd.notna(row['time']) else None,
                'alt_MSL_m': float(row['hMSL']),
                'alt_AGL_m': float(row.get('alt_agl', 0)),
                'ground_speed_mps': float(row['ground_speed']),
                'vz_mps': float(row.get('vz', 0))
            })
            
        # Create track feature
        track_feature = geojson.Feature(
            geometry=geojson.LineString(coordinates),
            properties={
                'name': 'GPS Track',
                'type': 'track',
                'vertex_properties': properties_list
            }
        )
        features.append(track_feature)
        
        # Add event markers
        if phases.get('exit'):
            exit_data = phases['exit']
            features.append(self._create_point_feature(
                exit_data, 'Exit', 'exit'
            ))
            
        if phases.get('deployment'):
            deploy_data = phases['deployment']
            features.append(self._create_point_feature(
                deploy_data, 'Deployment', 'deployment'
            ))
            
        if phases.get('landing'):
            landing_data = phases['landing']
            features.append(self._create_point_feature(
                landing_data, 'Landing', 'landing'
            ))
            
        # Create FeatureCollection
        feature_collection = geojson.FeatureCollection(features)
        
        # Save to file
        output_path = self.output_dir / f"{base_name}.geojson"
        with open(output_path, 'w') as f:
            geojson.dump(feature_collection, f, indent=2)
            
        logger.info(f"Generated GeoJSON: {output_path}")
        return str(output_path)
        
    def _create_point_feature(self, phase_data: Dict, label: str, 
                              event_type: str) -> geojson.Feature:
        """Create a point feature for an event."""
        return geojson.Feature(
            geometry=geojson.Point([
                phase_data['lon'],
                phase_data['lat'],
                phase_data.get('alt_msl', 0)
            ]),
            properties={
                'name': label,
                'type': event_type,
                'time': phase_data['time'].isoformat() if 'time' in phase_data and pd.notna(phase_data['time']) else None,
                'alt_MSL_m': phase_data.get('alt_msl', 0),
                'alt_AGL_m': phase_data.get('alt_agl', 0)
            }
        )
        
    def generate_html_map(self, df: pd.DataFrame, phases: Dict,
                         events: Dict, base_name: str,
                         units: str = "metric") -> str:
        """
        Generate interactive HTML map using Folium.
        
        Args:
            df: DataFrame with GPS track data
            phases: Detected phases dictionary
            events: Formatted events dictionary
            base_name: Base filename
            units: Display units
            
        Returns:
            Path to generated HTML file
        """
        # Calculate map center
        center_lat = df['lat'].mean()
        center_lon = df['lon'].mean()
        
        # Create base map
        m = folium.Map(
            location=[center_lat, center_lon],
            zoom_start=13,
            tiles='OpenStreetMap',
            prefer_canvas=True
        )
        
        # Add other tile layers
        folium.TileLayer('CartoDBPositron', name='Light Map').add_to(m)
        folium.TileLayer('CartoDBDark_Matter', name='Dark Map').add_to(m)
        
        # Prepare altitude colors (normalize to 0-1 range)
        if 'alt_agl' in df.columns:
            alt_normalized = (df['alt_agl'] - df['alt_agl'].min()) / (df['alt_agl'].max() - df['alt_agl'].min())
        else:
            alt_normalized = (df['hMSL'] - df['hMSL'].min()) / (df['hMSL'].max() - df['hMSL'].min())
            
        # Create gradient colormap
        colormap = self._create_altitude_colormap(alt_normalized)
        
        # Add track segments with altitude-based colors
        for i in range(len(df) - 1):
            segment_coords = [
                [df.iloc[i]['lat'], df.iloc[i]['lon']],
                [df.iloc[i+1]['lat'], df.iloc[i+1]['lon']]
            ]
            
            # Get color for this segment based on altitude
            color = self._get_color_for_altitude(alt_normalized.iloc[i])
            
            # Add segment with popup info
            popup_text = self._format_popup(df.iloc[i], units)
            
            folium.PolyLine(
                segment_coords,
                color=color,
                weight=3,
                opacity=0.8,
                popup=folium.Popup(popup_text, max_width=300)
            ).add_to(m)
            
        # Add event markers
        if phases.get('exit'):
            self._add_event_marker(m, phases['exit'], 'Exit', 'red', 'plane', units)
            
        if phases.get('deployment'):
            self._add_event_marker(m, phases['deployment'], 'Deployment', 'orange', 'parachute-box', units)
            
        if phases.get('landing'):
            self._add_event_marker(m, phases['landing'], 'Landing', 'green', 'flag-checkered', units)
            
        # Add pattern markers if available
        if phases.get('pattern'):
            pattern = phases['pattern']
            if 'downwind' in pattern:
                self._add_pattern_marker(m, pattern['downwind'], 'Downwind', 'blue', units)
            if 'base' in pattern:
                self._add_pattern_marker(m, pattern['base'], 'Base', 'purple', units)
            if 'final' in pattern:
                self._add_pattern_marker(m, pattern['final'], 'Final', 'darkblue', units)
                
        # Add layer control
        folium.LayerControl().add_to(m)
        
        # Add altitude legend
        self._add_altitude_legend(m, df, units)
        
        # Add fullscreen button
        plugins.Fullscreen().add_to(m)
        
        # Add measurement tool
        plugins.MeasureControl(primary_length_unit='meters').add_to(m)
        
        # Save map
        output_path = self.output_dir / f"{base_name}.html"
        m.save(str(output_path))
        
        logger.info(f"Generated HTML map: {output_path}")
        return str(output_path)
        
    def _create_altitude_colormap(self, alt_normalized: pd.Series) -> Dict:
        """Create altitude-based colormap."""
        # Define color gradient (blue -> green -> yellow -> red)
        colors = [
            (0.0, '#0000FF'),  # Blue (low)
            (0.33, '#00FF00'), # Green
            (0.67, '#FFFF00'), # Yellow
            (1.0, '#FF0000')   # Red (high)
        ]
        return colors
        
    def _get_color_for_altitude(self, alt_norm: float) -> str:
        """Get color for normalized altitude value."""
        if alt_norm <= 0.33:
            return '#0000FF'  # Blue
        elif alt_norm <= 0.67:
            return '#00FF00'  # Green
        elif alt_norm <= 0.9:
            return '#FFFF00'  # Yellow
        else:
            return '#FF0000'  # Red
            
    def _format_popup(self, row: pd.Series, units: str) -> str:
        """Format popup text for track point."""
        if units == "imperial":
            alt_text = f"{row['hMSL'] * 3.28084:.0f} ft MSL"
            speed_text = f"{row['ground_speed'] * 2.23694:.1f} mph"
            vz_text = f"{row.get('vz', 0) * 3.28084:.0f} ft/s"
        else:
            alt_text = f"{row['hMSL']:.0f} m MSL"
            speed_text = f"{row['ground_speed']:.1f} m/s"
            vz_text = f"{row.get('vz', 0):.1f} m/s"
            
        time_str = row['time'].strftime('%H:%M:%S') if pd.notna(row['time']) else 'N/A'
        
        return f"""
        <div style="font-family: monospace;">
            <b>Time:</b> {time_str}<br>
            <b>Altitude:</b> {alt_text}<br>
            <b>Ground Speed:</b> {speed_text}<br>
            <b>Vertical Speed:</b> {vz_text}<br>
            <b>Position:</b> {row['lat']:.6f}, {row['lon']:.6f}
        </div>
        """
        
    def _add_event_marker(self, map_obj: folium.Map, event_data: Dict,
                         label: str, color: str, icon: str, units: str):
        """Add event marker to map."""
        if units == "imperial":
            alt_text = f"{event_data.get('alt_msl', 0) * 3.28084:.0f} ft MSL / {event_data.get('alt_agl', 0) * 3.28084:.0f} ft AGL"
        else:
            alt_text = f"{event_data.get('alt_msl', 0):.0f} m MSL / {event_data.get('alt_agl', 0):.0f} m AGL"
            
        time_str = event_data['time'].strftime('%H:%M:%S') if 'time' in event_data and pd.notna(event_data['time']) else 'N/A'
        
        popup_html = f"""
        <div style="font-family: monospace;">
            <b>{label}</b><br>
            <b>Time:</b> {time_str}<br>
            <b>Altitude:</b> {alt_text}<br>
            <b>Position:</b> {event_data['lat']:.6f}, {event_data['lon']:.6f}
        </div>
        """
        
        folium.Marker(
            location=[event_data['lat'], event_data['lon']],
            popup=folium.Popup(popup_html, max_width=300),
            tooltip=f"{label}: {alt_text}",
            icon=folium.Icon(color=color, icon='info-sign')
        ).add_to(map_obj)
        
    def _add_pattern_marker(self, map_obj: folium.Map, pattern_data: Dict,
                           label: str, color: str, units: str):
        """Add landing pattern marker."""
        if units == "imperial":
            alt_text = f"{pattern_data.get('alt_agl', 0) * 3.28084:.0f} ft AGL"
        else:
            alt_text = f"{pattern_data.get('alt_agl', 0):.0f} m AGL"
            
        lat = pattern_data.get('lat', 0)
        lon = pattern_data.get('lon', 0)
        
        # Get position from dataframe if not in pattern data
        if lat == 0 or lon == 0:
            return  # Skip if no position
            
        folium.CircleMarker(
            location=[lat, lon],
            radius=5,
            color=color,
            fill=True,
            fillColor=color,
            fillOpacity=0.6,
            popup=f"{label}: {alt_text}",
            tooltip=f"{label}"
        ).add_to(map_obj)
        
    def _add_altitude_legend(self, map_obj: folium.Map, df: pd.DataFrame, units: str):
        """Add altitude color legend to map."""
        if units == "imperial":
            max_alt = df['hMSL'].max() * 3.28084
            min_alt = df['hMSL'].min() * 3.28084
            unit_label = "ft MSL"
        else:
            max_alt = df['hMSL'].max()
            min_alt = df['hMSL'].min()
            unit_label = "m MSL"
            
        legend_html = f'''
        <div style="position: fixed; 
                    bottom: 50px; right: 50px; width: 200px; height: 150px; 
                    background-color: white; border:2px solid grey; z-index:9999; 
                    font-size:14px; padding: 10px">
            <p style="margin: 0;"><b>Altitude ({unit_label})</b></p>
            <div style="background: linear-gradient(to top, #0000FF, #00FF00, #FFFF00, #FF0000); 
                        width: 20px; height: 100px; display: inline-block; margin-right: 10px;">
            </div>
            <div style="display: inline-block; vertical-align: top;">
                <div style="margin-bottom: 35px;">{max_alt:.0f}</div>
                <div style="margin-bottom: 35px;">{(max_alt + min_alt) / 2:.0f}</div>
                <div>{min_alt:.0f}</div>
            </div>
        </div>
        '''
        
        map_obj.get_root().html.add_child(folium.Element(legend_html))