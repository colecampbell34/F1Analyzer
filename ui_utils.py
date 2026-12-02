from dash import html
import dash_bootstrap_components as dbc

def _friendly_error(e):
    """Translate provider and data-quality failures without exposing responses."""
    msg = str(e)
    lower_msg = msg.lower()
    kind = getattr(e, 'kind', None)
    if kind == 'rate_limited':
        return "The public timing service is busy. Please wait a moment and try again."
    if kind == 'not_found':
        return "This completed session is not available in the supported 2023+ historical archive."
    if kind in {'network', 'http_error'}:
        return "The public F1 data service did not respond. Please retry shortly."
    if kind in {'malformed', 'oversize'}:
        return "The public F1 data service returned incomplete or invalid records for this view."
    if 'track-position data is unavailable' in lower_msg or 'position samples' in lower_msg:
        return "Track-position samples are missing for one selected lap. Speed and pedal traces can still be compared."
    if 'no usable speed trace' in lower_msg or 'speed samples' in lower_msg:
        return "This lap has no usable speed trace in the published data. Choose another lap or use the Fastest option."
    if 'selected lap' in lower_msg and 'time or duration' in lower_msg:
        return "That lap has no published start time or duration, so its telemetry cannot be selected."
    if 'completed session' in lower_msg or 'historical archive' in lower_msg:
        return "Choose a completed session from the 2023 onward historical archive."
    if (
        'data has not been loaded' in lower_msg
        or ('has not been loaded' in lower_msg and 'session.load' in lower_msg)
        or 'session does not exist' in lower_msg
    ):
        return (
            "The timing service returned incomplete session data. Please retry shortly; the archive may still be syncing."
        )
    if '404' in msg:
        return "This session's data is not available yet. It may still be in progress or awaiting publication."
    if '503' in msg or '502' in msg or 'Connection' in lower_msg:
        return "The F1 data server is temporarily unavailable. Please try again in a few minutes."
    if 'timeout' in lower_msg:
        return "The data request timed out. This can happen on the first load — please try again."
    if 'no lap data' in lower_msg or 'no laps' in lower_msg:
        return "Lap data is not available for this session yet. The event may still be in progress or not published."
    if 'did not set a valid lap' in msg:
        return msg
    if 'no valid published lap time' in lower_msg:
        return "That lap has no published timing. Choose one of the listed completed laps."
    if 'after' in lower_msg and 'telemetry' in lower_msg and 'attempt' in lower_msg:
        return "The data service could not retrieve telemetry after retrying. Please try again shortly."
    if 'no usable speed trace after checking alternate valid laps' in lower_msg:
        return (
            "No usable speed trace was published for this driver's valid laps. Timing and AI analysis remain available."
        )
    if 'no usable speed trace' in lower_msg:
        return "That selected lap has no usable speed trace in the published timing data. Try the driver's Fastest lap."
    if 'selected lap' in lower_msg and 'telemetry' in lower_msg:
        return "That lap does not have a complete telemetry trace. Try the driver's Fastest lap."
    if 'telemetry data is not available' in lower_msg or 'telemetry' in lower_msg:
        return "Telemetry data is not available or is incomplete for this session in the historical feed."
    if 'date' in lower_msg or 'columns' in lower_msg:
        return "Telemetry data is incomplete or has missing timestamps for this session."
    return "Something went wrong loading this view. Please try again or select another completed session."

def _build_leaderboard_children(session, session_name, year=None, race=None):
    import pandas as pd
    from data import get_best_lap, is_practice, resolve_driver_color

    _is_practice = is_practice(session_name)
    _is_shootout = 'Shootout' in session_name
    
    parts = []
    if year: parts.append(str(year))
    if race:
        # Shorten 'Grand Prix' to 'GP' and add to title.
        race_clean = str(race).replace('Grand Prix', 'GP')
        parts.append(race_clean)
    if session_name: parts.append(str(session_name))
    subtitle = " ".join(parts) if parts else ""
    
    leaderboard_children = [
        html.Div(subtitle, style={
            'fontSize': '0.72rem',
            'color': '#888',
            'marginBottom': '0.4rem',
            'marginTop': '-0.2rem',
            'fontStyle': 'italic',
            'textAlign': 'center',
            'borderBottom': '1px solid #444',
            'paddingBottom': '0.3rem',
            'whiteSpace': 'nowrap',
            'overflow': 'hidden',
            'textOverflow': 'ellipsis'
        })
    ] if subtitle else []

    if (_is_practice or _is_shootout) and session is not None and not session.laps.empty:
        drivers_data = []
        all_drivers = session.drivers['abbreviation'].dropna().unique().tolist()

        for drv in all_drivers:
            if not isinstance(drv, str) or len(drv) != 3:
                continue
            fastest_lap = get_best_lap(session, drv)
            lap_time = pd.to_numeric(fastest_lap.get('lap_duration'), errors='coerce') if fastest_lap is not None else float('nan')

            color = resolve_driver_color(drv, session)

            drivers_data.append({'Abbreviation': drv, 'LapTime': lap_time, 'TeamColor': color})

        valid_times = sorted([d for d in drivers_data if pd.notna(d['LapTime'])],
                             key=lambda x: x['LapTime'])
        no_times = [d for d in drivers_data if pd.isna(d['LapTime'])]
        sorted_drivers = valid_times + no_times

        leader_time = sorted_drivers[0]['LapTime'] if sorted_drivers and pd.notna(
            sorted_drivers[0]['LapTime']) else None

        for idx, r in enumerate(sorted_drivers):
            pos_str = f"P{idx + 1}" if pd.notna(r['LapTime']) else "N/A"

            if pd.notna(r['LapTime']):
                if idx == 0 or leader_time is None:
                    delta = float(r['LapTime'])
                    mins = int(delta // 60)
                    secs = delta % 60
                    time_str = f"{mins}:{secs:06.3f}"
                else:
                    gap = float(r['LapTime']) - float(leader_time)
                    time_str = f"+{gap:.3f}s"
            else:
                time_str = "NO TIME"

            row_div = html.Div([
                html.Span(f"{pos_str} ",
                          style={'width': '30px', 'display': 'inline-block', 'color': '#888'}),
                html.Strong(f"{r['Abbreviation']}",
                            style={'color': r['TeamColor'], 'width': '50px', 'display': 'inline-block'}),
                html.Span(f"{time_str}", style={'color': '#ccc', 'float': 'right'})
            ], style={'padding': '0.2rem 0', 'borderBottom': '1px solid #333', 'fontSize': '0.85rem'})

            leaderboard_children.append(row_div)
    else:
        if session is not None and not session.results.empty:
            results_df = session.results.copy()
            results_df['Position_Num'] = pd.to_numeric(results_df['position'], errors='coerce')
            results_df = results_df.sort_values(by='Position_Num')

            leader_time = None
            is_race = session_name.casefold() in ['race', 'sprint', 'sprint race']

            for _, row in results_df.iterrows():
                abbr = row.get('abbreviation', '')
                if not isinstance(abbr, str) or len(abbr) != 3:
                    continue

                pos = row.get('position', '?')
                pos_str = f"P{int(pos)}" if pd.notna(pos) else "N/A"

                color = resolve_driver_color(abbr, session)

                if is_race:
                    raw_time = row.get('race_time')
                else:
                    best_lap = get_best_lap(session, abbr)
                    raw_time = (
                        best_lap.get('lap_duration')
                        if best_lap is not None
                        else row.get('best_lap_time')
                    )

                raw_status = row.get('status')
                status = '' if pd.isna(raw_status) else str(raw_status).strip().upper()
                known_nonfinish = status in {'DNF', 'DNS', 'DSQ'}
                has_time = pd.notna(raw_time)
                if is_race and known_nonfinish:
                    time_str = status
                elif is_race and not has_time:
                    # Some result feeds omit both the race time and the
                    # retirement flag. Keep those rows readable and avoid
                    # rendering a formatted NaN gap.
                    gap_value = row.get('gap')
                    has_lap_gap = isinstance(gap_value, str) and 'lap' in gap_value.casefold()
                    if has_lap_gap:
                        time_str = gap_value
                    elif pd.isna(row.get('position')):
                        time_str = 'DNF'
                    else:
                        time_str = status or 'FINISHED'
                elif has_time:
                    if leader_time is None:
                        leader_time = float(raw_time)
                        mins = int(leader_time // 60)
                        secs = leader_time % 60
                        time_str = f"{mins}:{secs:06.3f}"
                    else:
                        if is_race:
                            gap = row.get('gap')
                            if isinstance(gap, str) and 'lap' in gap.casefold():
                                time_str = gap
                            else:
                                try:
                                    gap_value = float(gap)
                                    time_str = f"+{gap_value:.3f}s" if pd.notna(gap_value) else f"+{float(raw_time) - leader_time:.3f}s"
                                except (TypeError, ValueError):
                                    time_str = f"+{float(raw_time) - leader_time:.3f}s"
                        else:
                            gap = float(raw_time) - leader_time
                            time_str = f"+{gap:.3f}s"
                else:
                    time_str = row.get('status', '') if isinstance(row.get('status'), str) else ""

                row_div = html.Div([
                    html.Span(f"{pos_str} ",
                              style={'width': '30px', 'display': 'inline-block', 'color': '#888'}),
                    html.Strong(f"{abbr}",
                                style={'color': color, 'width': '50px', 'display': 'inline-block'}),
                    html.Span(f"{time_str}", style={'color': '#ccc', 'float': 'right'})
                ], style={'padding': '0.2rem 0', 'borderBottom': '1px solid #333', 'fontSize': '0.85rem'})

                leaderboard_children.append(row_div)

    return leaderboard_children


def _downsample(df, max_points=2000):
    """Downsample a DataFrame to max_points rows via even spacing. Visually identical at chart resolution."""
    if len(df) <= max_points:
        return df
    step = max(1, len(df) // max_points)
    return df.iloc[::step].reset_index(drop=True)


def _hex_to_rgba(hex_val, opacity):
    h = hex_val.lstrip('#')
    rgb = tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    return f'rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {opacity})'


BASE_LAYOUT = dict(
    template='plotly_dark',
    margin=dict(l=48, r=28, t=54, b=42),
    hovermode='x unified',
    font=dict(family='Arial Narrow, Roboto Condensed, Segoe UI, Arial, sans-serif', color='#eceae4'),
    paper_bgcolor='#101216',
    plot_bgcolor='#101216',
    hoverlabel=dict(bgcolor='#20242a', bordercolor='#555b63', font=dict(color='#f3f1ec')),
    legend=dict(bgcolor='rgba(16,18,22,0.92)', bordercolor='#353a41', borderwidth=1)
)

def _apply_base_layout(fig, **kwargs):
    """Applies the base F1 analyzer layout, allowing kwargs to override specifics."""
    fig.update_layout(**BASE_LAYOUT)
    fig.update_layout(**kwargs)
    fig.update_xaxes(gridcolor='rgba(255,255,255,0.075)', zerolinecolor='rgba(255,255,255,0.18)')
    fig.update_yaxes(gridcolor='rgba(255,255,255,0.075)', zerolinecolor='rgba(255,255,255,0.18)')
    return fig
